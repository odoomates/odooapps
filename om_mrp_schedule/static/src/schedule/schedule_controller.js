import { onWillStart, proxy } from "@odoo/owl";

import { serializeDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { useDebounced } from "@web/core/utils/timing";
import { GanttController } from "@om_web_gantt/gantt_controller";

const { DateTime } = luxon;

const WORKORDER_LEGEND = [
    { color: 11, label: _t("Blocked") },
    { color: 4, label: _t("To Do") },
    { color: 3, label: _t("In Progress") },
    { color: 10, label: _t("Done") },
];
const ORDER_LEGEND = [
    { color: 8, label: _t("Draft") },
    { color: 4, label: _t("Confirmed") },
    { color: 3, label: _t("In Progress") },
    { color: 2, label: _t("To Close") },
    { color: 10, label: _t("Done") },
];
const ALERT_LEGEND = [
    { icon: "swap_horiz", label: _t("Conflict") },
    { icon: "link_off", label: _t("Broken dependency") },
    { icon: "deployed_code", label: _t("Missing components") },
    { icon: "schedule", label: _t("Late order") },
];

export class ScheduleGanttController extends GanttController {
    static template = "om_mrp_schedule.GanttController";

    setup() {
        super.setup();
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.panel = proxy({
            show: true,
            orders: [],
            length: 0,
            search: "",
            backward: false,
            unfolded: {},
            drag: null, // { order, workorder }
        });
        this.searchOrders = useDebounced(() => this.loadOrders(), 300);
        // the model loads again after each change: the orders to plan follow
        const load = this.model.load.bind(this.model);
        this.model.load = async (params) => {
            await Promise.all([load(params), params ? null : this.loadOrders()]);
        };
        onWillStart(() => this.loadOrders());
    }

    get legend() {
        return this.model.isWorkorder ? WORKORDER_LEGEND : ORDER_LEGEND;
    }

    get alertLegend() {
        return ALERT_LEGEND;
    }

    // ------------------------------------------------------------------
    // Orders to plan
    // ------------------------------------------------------------------

    async loadOrders() {
        const { orders, length } = await this.orm.call("mrp.production", "schedule_unplanned", [], {
            search: this.panel.search,
        });
        Object.assign(this.panel, { orders, length });
    }

    togglePanel() {
        this.panel.show = !this.panel.show;
    }

    onSearchInput(ev) {
        this.panel.search = ev.target.value;
        this.searchOrders();
    }

    toggleOrder(order) {
        this.panel.unfolded[order.id] = !this.panel.unfolded[order.id];
    }

    openOrder(order) {
        this.actionService.doAction({
            type: "ir.actions.act_window",
            res_model: "mrp.production",
            res_id: order.id,
            views: [[false, "form"]],
        });
    }

    /** Tell what was planned, and why the other orders were not. */
    notifyResult({ planned, errors }) {
        if (planned) {
            this.notification.add(
                planned === 1 ? _t("The order is planned.") : _t("%s orders are planned.", planned),
                { type: "success" }
            );
        }
        for (const error of errors) {
            this.notification.add(error, { type: "warning" });
        }
    }

    async planOrders(orders, params = {}) {
        try {
            const result = await this.orm.call(
                "mrp.production",
                "schedule_plan",
                [orders.map((order) => order.id)],
                {
                    ...params,
                    expected: Object.fromEntries(orders.map((order) => [order.id, order.stamp])),
                }
            );
            this.notifyResult(result);
        } finally {
            await this.model.load();
        }
    }

    planOrder(order) {
        return this.planOrders([order], { backward: this.panel.backward });
    }

    planAll() {
        return this.planOrders(this.panel.orders, { backward: this.panel.backward });
    }

    // ------------------------------------------------------------------
    // Drag an order or one of its work orders from the panel
    // ------------------------------------------------------------------

    onDragStart(ev, order, workorder = null) {
        ev.stopPropagation();
        if (!this.model.canWrite) {
            ev.preventDefault();
            return;
        }
        ev.dataTransfer.setData("application/x-om-mrp-schedule", String(order.id));
        ev.dataTransfer.effectAllowed = "move";
        this.panel.drag = { order, workorder };
    }

    onDragEnd() {
        this.panel.drag = null;
        this.clearDropTarget();
    }

    clearDropTarget() {
        for (const el of document.querySelectorAll(".o_schedule_drop_target")) {
            el.classList.remove("o_schedule_drop_target");
        }
    }

    findRow(key, rows = this.model.data.rows) {
        for (const row of rows) {
            const found = row.key === key ? row : this.findRow(key, row.children);
            if (found) {
                return found;
            }
        }
        return null;
    }

    /** @returns {{ row: Object, start: DateTime, el: HTMLElement }|null} row and time under the pointer */
    dropTargetAt(ev) {
        const rowEl = ev.target.closest?.(".o_gantt_row[data-row-key]");
        const row = rowEl && this.findRow(rowEl.dataset.rowKey);
        if (!row) {
            return null;
        }
        const rect = rowEl.querySelector(".o_gantt_row_content").getBoundingClientRect();
        const count = this.model.data.columns.length;
        const position = ((ev.clientX - rect.left) / rect.width) * count;
        if (position < 0 || position >= count) {
            return null;
        }
        return { row, start: this.model.positionToDate(position), el: rowEl };
    }

    onDragOver(ev) {
        if (!this.panel.drag) {
            return;
        }
        const target = this.dropTargetAt(ev);
        if (target) {
            ev.preventDefault();
            ev.dataTransfer.dropEffect = "move";
        }
        if (!target?.el.classList.contains("o_schedule_drop_target")) {
            this.clearDropTarget();
            target?.el.classList.add("o_schedule_drop_target");
        }
    }

    onDragLeave(ev) {
        if (!ev.currentTarget.contains(ev.relatedTarget)) {
            this.clearDropTarget();
        }
    }

    async onDrop(ev) {
        const drag = this.panel.drag;
        const target = drag && this.dropTargetAt(ev);
        this.onDragEnd();
        if (!target) {
            return;
        }
        ev.preventDefault();
        const start = serializeDateTime(target.start);
        const { order } = drag;
        // an order with one work order goes where it is dropped, like a work order
        const workorder = drag.workorder || (order.workorders.length === 1 && order.workorders[0]);
        const workcenterId = this.model.getRowWorkcenter(target.row);
        if (!workorder || (!drag.workorder && !workcenterId)) {
            await this.planOrders([order], { start });
            return;
        }
        try {
            await this.orm.call("mrp.workorder", "schedule_move", [[workorder.id]], {
                start,
                workcenter_id: workcenterId,
                expected: { [workorder.id]: workorder.stamp },
            });
        } finally {
            await this.model.load();
        }
    }

    formatDeadline(order) {
        return DateTime.fromSQL(order.deadline, { zone: "utc" })
            .toLocal()
            .toLocaleString(DateTime.DATE_MED);
    }

    formatDuration(minutes) {
        const total = Math.round(minutes);
        return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
    }

    // ------------------------------------------------------------------
    // Selected bars
    // ------------------------------------------------------------------

    get selectedIds() {
        return this.model.selection.ids;
    }

    clearSelection() {
        this.model.selection.ids = [];
    }

    async callSelection(method) {
        const ids = [...this.selectedIds];
        const result = await this.model.callServer(method, ids, {
            expected: this.model.getStamps(ids),
        });
        this.clearSelection();
        if (result.errors) {
            this.notifyResult(result.errors.length ? result : { planned: 0, errors: [] });
        }
    }
}
