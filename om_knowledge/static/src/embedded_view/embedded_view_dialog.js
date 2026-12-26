import { Component, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { DomainSelector } from "@web/core/domain_selector/domain_selector";
import { _t } from "@web/core/l10n/translation";

/**
 * The settings of an embedded view: its title, list or kanban, and the filter of the records.
 */
export class KnowledgeEmbeddedViewDialog extends Component {
    static template = "om_knowledge.EmbeddedViewDialog";
    static components = { Dialog, DomainSelector };
    static props = {
        close: Function,
        resModel: String,
        modelName: String,
        viewType: { type: String, optional: true },
        domain: { type: String, optional: true },
        title: { type: String, optional: true },
        onConfirm: Function,
    };
    static defaultProps = { viewType: "list", domain: "[]", title: "" };

    setup() {
        this.state = useState({
            viewType: this.props.viewType,
            domain: this.props.domain,
            title: this.props.title || this.props.modelName,
        });
    }

    get dialogTitle() {
        return _t("Embed %s", this.props.modelName);
    }

    get viewTypes() {
        return [
            { id: "list", label: _t("List"), icon: "fa fa-list" },
            { id: "kanban", label: _t("Kanban"), icon: "oi oi-view-kanban" },
        ];
    }

    confirm() {
        this.props.onConfirm({
            viewType: this.state.viewType,
            domain: this.state.domain,
            title: this.state.title.trim() || this.props.modelName,
        });
        this.props.close();
    }
}
