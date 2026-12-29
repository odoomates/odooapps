import { proxy } from "@odoo/owl";

import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { serializeDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { GanttModel } from "@om_web_gantt/gantt_model";

/**
 * Model of the production schedule. The bars are moved by the methods of the server that plan on the
 * working hours of the work centers, never by writing the dates. Each call sends the stamps of the
 * records on the screen: the server refuses to change what somebody else moved in the meantime.
 */
export class ScheduleGanttModel extends GanttModel {
    static services = ["dialog"];

    setup(params, services) {
        super.setup(params, services);
        this.dialog = services.dialog;
        this.selection = proxy({ ids: [] });
    }

    get isWorkorder() {
        return this.resModel === "mrp.workorder";
    }

    get canDrag() {
        // the end of an order is computed: the server plans, whether the dates are writable or not
        return this.canWrite;
    }

    get stepsPerColumn() {
        // production is planned by the hour in a week, not by half days
        return this.meta.scale === "week" ? 24 : super.stepsPerColumn;
    }

    async fetchData(meta) {
        const data = await super.fetchData(meta);
        this.selection.ids = this.selection.ids.filter((id) => id in data.records);
        return data;
    }

    isLocked(record) {
        return Boolean(record.raw.schedule_locked);
    }

    toggleSelection(record) {
        const { ids } = this.selection;
        this.selection.ids = ids.includes(record.id)
            ? ids.filter((id) => id !== record.id)
            : [...ids, record.id];
    }

    getStamps(ids) {
        return Object.fromEntries(
            ids.map((id) => [id, this.data.records[id].raw.schedule_stamp])
        );
    }

    /** @returns {number|false} the work center of a row, or of one of its parents */
    getRowWorkcenter(row) {
        const index = row.groupedBy.indexOf("workcenter_id");
        return index === -1 ? false : row.path[index];
    }

    canMoveToRow(fromRow, toRow) {
        // only the work center changes with the row: the order and the product are those of the record
        return toRow.groupedBy.every(
            (spec, index) =>
                fromRow.path[index] === toRow.path[index] ||
                (this.isWorkorder && spec === "workcenter_id" && toRow.path[index])
        );
    }

    async callServer(method, ids, kwargs) {
        try {
            return await this.orm.call(this.resModel, method, [ids], {
                ...kwargs,
                context: this.meta.context,
            });
        } finally {
            await this.load();
        }
    }

    /**
     * @param {Object} followers stamps of the work orders that come after the moved one
     * @returns {Promise<boolean|null>} move them too or not, null to give up the move
     */
    askToFollow(followers) {
        const count = Object.keys(followers).length;
        if (!count) {
            return Promise.resolve(false);
        }
        return new Promise((resolve) => {
            this.dialog.add(
                ConfirmationDialog,
                {
                    title: _t("Move the following work orders?"),
                    body:
                        count === 1
                            ? _t("One planned work order comes after this one. Move it too, with the same working time in between?")
                            : _t("%s planned work orders come after this one. Move them too, with the same working time in between?", count),
                    confirmLabel: _t("Move All"),
                    confirm: () => resolve(true),
                    cancelLabel: _t("Only This One"),
                    cancel: () => resolve(false),
                    dismiss: () => resolve(null),
                },
                { onClose: () => resolve(null) }
            );
        });
    }

    async reschedule(recordId, { start, stop, fromRow, toRow }) {
        const kwargs = {};
        if (!this.isWorkorder) {
            if (start) {
                await this.callServer("schedule_move", [recordId], {
                    start: serializeDateTime(start),
                    expected: this.getStamps([recordId]),
                });
            }
            return;
        }
        // a move has a row, a resize has none
        const resize = !toRow;
        if (start) {
            kwargs.start = serializeDateTime(start);
        }
        if (resize && stop) {
            kwargs.stop = serializeDateTime(stop);
        }
        if (toRow && toRow.key !== fromRow.key) {
            const workcenterId = this.getRowWorkcenter(toRow);
            if (workcenterId && workcenterId !== this.getRowWorkcenter(fromRow)) {
                kwargs.workcenter_id = workcenterId;
            }
        }
        if (!Object.keys(kwargs).length) {
            return;
        }
        const followers = await this.orm.call(this.resModel, "schedule_followers", [[recordId]], {
            workcenter_id: kwargs.workcenter_id,
        });
        const follow = await this.askToFollow(followers);
        if (follow === null) {
            return;
        }
        await this.callServer(resize ? "schedule_resize" : "schedule_move", [recordId], {
            ...kwargs,
            follow,
            expected: { ...this.getStamps([recordId]), ...(follow ? followers : {}) },
        });
    }
}
