import { Component, onWillStart, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";

const ICONS = { approved: "fa-check-circle", own: "fa-check-circle", rejected: "fa-times-circle" };
const COLORS = { approved: "text-success", own: "text-success", rejected: "text-danger" };

/**
 * Shown instead of running a button that still needs an approval: for each record
 * who has to approve, what they decided, and the buttons to approve, reject or ask.
 */
export class PenApprovalAction extends Component {
    static template = "om_pen.ApprovalAction";
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.params = this.props.action.params;
        this.state = useState({ records: null });
        onWillStart(() => this.load());
    }

    async load() {
        const { model, res_id, res_ids, button_name, button_type } = this.params;
        this.state.records = await Promise.all(
            (res_ids || [res_id]).map((id) =>
                this.orm.call("om.pen.approval.rule", "approval_status", [model, id, button_name, button_type])
            )
        );
    }

    get hidden() {
        return (this.params.count || 1) - this.state.records.length;
    }

    get hiddenText() {
        return _t("%s more records need an approval too: they come here once these are approved.", this.hidden);
    }

    allIn(states) {
        return this.state.records.every((record) => record.rules.every((rule) => states.includes(rule.state)));
    }

    get allApproved() {
        return !this.hidden && this.allIn(["approved"]);
    }

    /** the approvals are all given, some of them by the person looking */
    get allGiven() {
        return !this.hidden && !this.allApproved && this.allIn(["approved", "own"]);
    }

    icon(rule) {
        return ICONS[rule.state] || "fa-hourglass-o";
    }

    color(rule) {
        return COLORS[rule.state] || "text-warning";
    }

    async decide(record, rule, approved) {
        try {
            await this.orm.call("om.pen.approval.rule", "approval_decide", [
                rule.id,
                record.res_id,
                approved,
                record.mark,
            ]);
        } finally {
            await this.load();
        }
    }

    async ask(record, rule) {
        await this.orm.call("om.pen.approval.rule", "approval_request", [rule.id, record.res_id]);
        this.notification.add(_t("%s has been asked.", rule.approver), { type: "success" });
        await this.load();
    }

    close() {
        this.action.doAction({ type: "ir.actions.act_window_close" });
    }
}

registry.category("actions").add("om_pen.approval", PenApprovalAction);
