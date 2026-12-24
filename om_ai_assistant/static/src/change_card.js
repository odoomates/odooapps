import { Component, proxy, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

/** A change the AI proposes: what is there now, what would be there, and the choice of the user. */
export class ChangeCard extends Component {
    static template = "om_ai_assistant.ChangeCard";

    props = useProps({
        change: t.object(),
        openRecord: t.function(),
        /** (change, "apply" | "discard" | "undo") => notice for the user, if any */
        decide: t.function(),
    });

    setup() {
        this.state = proxy({ busy: false, notice: "" });
    }

    get title() {
        const { operation, model_label, rows } = this.props.change;
        if (operation === "note") {
            return _t("Add a note");
        }
        if (operation === "create") {
            return rows.length > 1
                ? _t("Create %(count)s: %(model)s", { count: rows.length, model: model_label })
                : _t("Create: %s", model_label);
        }
        return rows.length > 1
            ? _t("Update %(count)s: %(model)s", { count: rows.length, model: model_label })
            : _t("Update: %s", model_label);
    }

    get stateLabel() {
        return {
            applied: _t("Applied"),
            discarded: _t("Discarded"),
            expired: _t("Too old: ask again"),
            undone: _t("Undone"),
        }[this.props.change.state];
    }

    async decide(choice) {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        this.state.notice = "";
        try {
            this.state.notice = (await this.props.decide(this.props.change, choice)) || "";
        } finally {
            this.state.busy = false;
        }
    }
}
