import { Component, proxy, t, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { DomainSelector } from "@web/core/domain_selector/domain_selector";
import { _t } from "@web/core/l10n/translation";

/**
 * The settings of an embedded view: its title, list or kanban, and the filter of the records.
 */
export class KnowledgeEmbeddedViewDialog extends Component {
    static template = "om_knowledge.EmbeddedViewDialog";
    static components = { Dialog, DomainSelector };
    props = useProps({
        close: t.function(),
        resModel: t.string(),
        modelName: t.string(),
        viewType: t.string().optional("list"),
        domain: t.string().optional("[]"),
        title: t.string().optional(""),
        onConfirm: t.function(),
    });

    setup() {
        this.state = proxy({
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
            { id: "list", label: _t("List"), icon: "list" },
            { id: "kanban", label: _t("Kanban"), icon: "view_kanban" },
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
