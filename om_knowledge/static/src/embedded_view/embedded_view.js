import { Component, onWillStart, useState, useSubEnv } from "@odoo/owl";
import {
    getEmbeddedProps,
    StateChangeManager,
    useEmbeddedState,
} from "@html_editor/others/embedded_component_utils";
import { Domain } from "@web/core/domain";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { getDefaultConfig, View } from "@web/views/view";
import { KnowledgeEmbeddedViewDialog } from "./embedded_view_dialog";

export const EMBEDDED_VIEW_NAME = "omKnowledgeView";
const EMBEDDED_VIEW_LIMIT = 20;

/**
 * A live list or kanban of records inside an article. The records are read with the rights of the reader: each
 * one sees the records they may see, and nothing when they may not read that kind of record.
 */
export class KnowledgeEmbeddedView extends Component {
    static template = "om_knowledge.EmbeddedView";
    static components = { View };
    static props = {
        host: Object,
        resModel: String,
        viewType: { type: String, optional: true },
        domain: { type: String, optional: true },
        title: { type: String, optional: true },
    };
    static defaultProps = { viewType: "list", domain: "[]", title: "" };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.info = useState({ allowed: false, loaded: false, name: "" });
        useSubEnv({ config: { ...getDefaultConfig(), views: [] } });
        onWillStart(async () => {
            const info = await this.orm.call("om.knowledge.article", "get_embedded_view_info", [
                this.props.resModel,
            ]);
            Object.assign(this.info, info, { loaded: true });
        });
    }

    get settings() {
        return this.props;
    }

    get editable() {
        return false;
    }

    get title() {
        return this.settings.title || this.info.name;
    }

    get domain() {
        try {
            return new Domain(this.settings.domain || "[]").toList({ ...user.context, uid: user.userId });
        } catch {
            return [];
        }
    }

    get viewKey() {
        return `${this.settings.viewType}|${this.settings.domain}`;
    }

    get viewProps() {
        const type = this.settings.viewType === "kanban" ? "kanban" : "list";
        return {
            type,
            resModel: this.props.resModel,
            views: [[false, type]],
            domain: this.domain,
            context: { create: false, edit: false, delete: false },
            display: { controlPanel: false, searchPanel: false },
            noBreadcrumbs: true,
            readonly: true,
            allowSelectors: false,
            limit: EMBEDDED_VIEW_LIMIT,
            selectRecord: (resId) => this.openRecord(resId),
            createRecord: () => {},
        };
    }

    openRecord(resId) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: this.props.resModel,
            res_id: resId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openAll() {
        const type = this.settings.viewType === "kanban" ? "kanban" : "list";
        return this.action.doAction({
            type: "ir.actions.act_window",
            name: this.title,
            res_model: this.props.resModel,
            domain: this.domain,
            views: [
                [false, type],
                [false, "form"],
            ],
            target: "current",
        });
    }
}

/**
 * The embedded view in the editor: the same view, with its settings.
 */
export class KnowledgeEditableEmbeddedView extends KnowledgeEmbeddedView {
    setup() {
        super.setup();
        this.dialog = useService("dialog");
        this.state = useEmbeddedState(this.props.host);
    }

    get settings() {
        return this.state;
    }

    get editable() {
        return true;
    }

    openSettings() {
        this.dialog.add(KnowledgeEmbeddedViewDialog, {
            resModel: this.props.resModel,
            modelName: this.info.name || this.props.resModel,
            viewType: this.state.viewType || "list",
            domain: this.state.domain || "[]",
            title: this.state.title || "",
            onConfirm: ({ viewType, domain, title }) => {
                Object.assign(this.state, { viewType, domain, title });
            },
        });
    }
}

export const embeddedViewEmbedding = {
    name: EMBEDDED_VIEW_NAME,
    Component: KnowledgeEditableEmbeddedView,
    getProps: (host) => ({ host, ...getEmbeddedProps(host) }),
    getStateChangeManager: (config) => new StateChangeManager(config),
};

export const readonlyEmbeddedViewEmbedding = {
    name: EMBEDDED_VIEW_NAME,
    Component: KnowledgeEmbeddedView,
    getProps: (host) => ({ host, ...getEmbeddedProps(host) }),
};
