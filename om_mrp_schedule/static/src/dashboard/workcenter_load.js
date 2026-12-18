import { Component, onWillStart, proxy, useProps } from "@odoo/owl";

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { formatFloat } from "@web/core/utils/numbers";
import { Layout } from "@web/search/layout";
import { useSetupAction } from "@web/search/action_hook";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

const { DateTime } = luxon;

export class WorkcenterLoad extends Component {
    static template = "om_mrp_schedule.WorkcenterLoad";
    static components = { Layout };
    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        const { date = null, scale = "day" } = this.props.state?.load || {};
        this.state = proxy({ date, scale, data: null });
        useSetupAction({
            getLocalState: () => ({ load: { date: this.state.date, scale: this.state.scale } }),
        });
        onWillStart(() => this.load());
    }

    get display() {
        return { controlPanel: {} };
    }

    get workcenters() {
        return this.state.data.workcenters;
    }

    async load() {
        this.state.data = await this.orm.call("mrp.workcenter", "schedule_dashboard", [], {
            date_from: this.state.date,
            scale: this.state.scale,
        });
    }

    setScale(scale) {
        this.state.scale = scale;
        return this.load();
    }

    navigate(direction) {
        const step = this.state.scale === "week" ? { weeks: 4 } : { days: 7 };
        const from = DateTime.fromISO(this.state.data.date_from);
        this.state.date = direction
            ? (direction > 0 ? from.plus(step) : from.minus(step)).toISODate()
            : null;
        return this.load();
    }

    number(value, digits = 1) {
        return formatFloat(value, { digits: [false, digits] });
    }

    percent(cell) {
        return cell.available ? Math.round((cell.planned * 100) / cell.available) : null;
    }

    cellTitle(workcenter, period, cell) {
        const title = _t("%(workcenter)s, %(period)s: %(planned)s h planned, %(available)s h available", {
            workcenter: workcenter.name,
            period: period.label,
            planned: this.number(cell.planned),
            available: this.number(cell.available),
        });
        return cell.over ? `${title} - ${_t("overload")}` : title;
    }

    openSchedule(workcenter, period) {
        const focusDate = DateTime.fromISO(period.date).toISO();
        this.actionService.doAction("om_mrp_schedule.action_mrp_workorder_schedule", {
            additionalContext: { search_default_workcenter_id: [workcenter.id] },
            props: {
                state: { ganttState: { scale: this.state.scale, focusDate } },
            },
        });
    }

    openLate(workcenter) {
        return this.openObject("action_schedule_late_workorders", workcenter);
    }

    async openObject(method, workcenter) {
        const action = await this.orm.call("mrp.workcenter", method, [[workcenter.id]]);
        this.actionService.doAction(action);
    }

    openLosses(workcenter) {
        this.actionService.doAction("mrp.mrp_workcenter_productivity_report", {
            additionalContext: {
                search_default_workcenter_id: [workcenter.id],
                search_default_workcenter_group: 0,
                search_default_loss_group: 1,
            },
        });
    }
}

registry.category("actions").add("om_mrp_schedule_workcenter_load", WorkcenterLoad);
