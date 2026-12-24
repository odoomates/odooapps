import { onMounted, onWillUnmount, usePlugin } from "@odoo/owl";
import { evaluateBooleanExpr } from "@web/core/py_js/py";
import { patch } from "@web/core/utils/patch";
import { session } from "@web/session";
import { FormController } from "@web/views/form/form_controller";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { ListController } from "@web/views/list/list_controller";

import { AiAssistantPlugin } from "./assistant_plugin";

/**
 * What a view shows, for the assistant: names and ids only. The server reads the
 * values itself, as saved, with the rights of the user and the privacy rules.
 */
class ScreenView {
    constructor(type, controller) {
        this.type = type;
        this.controller = controller;
    }

    get root() {
        return this.controller.model.root;
    }

    get isNew() {
        return this.type === "form" && !this.root?.resId;
    }

    get isDirty() {
        return this.type === "form" && Boolean(this.root?.dirty);
    }

    /** What identifies the screen; null while the view loads or has nothing to share. */
    get data() {
        const root = this.root;
        if (!root || this.isNew) {
            return null;
        }
        if (this.type === "form") {
            return { type: "form", model: root.resModel, res_id: root.resId };
        }
        const ticked = root.isDomainSelected ? [] : (root.selection || []).map((record) => record.resId);
        return {
            type: "list",
            model: root.resModel,
            domain: root.domain || [],
            ids: ticked.filter(Boolean),
            archived: root.context?.active_test === false,
        };
    }

    /** The fields the user sees on the form. */
    get fields() {
        if (this.type !== "form") {
            return undefined;
        }
        const names = new Set();
        for (const node of Object.values(this.controller.archInfo.fieldNodes || {})) {
            let hidden = false;
            try {
                hidden = evaluateBooleanExpr(node.invisible, this.root.evalContextWithVirtualIds);
            } catch {
                // a condition that cannot be read does not hide the field from the server's own checks
            }
            if (!hidden) {
                names.add(node.name);
            }
        }
        return [...names];
    }

    /** Whether values typed in the form are not saved yet, the field being typed in included. */
    async hasUnsavedValues() {
        return this.type === "form" && (this.isNew || (await this.root.isDirty()));
    }

    save() {
        return this.root.save();
    }

    shows({ model, ids }) {
        const root = this.root;
        return root?.resModel === model && (this.type !== "form" || ids.includes(root.resId));
    }

    /** Read the records again after a change, never over something being edited. */
    async reload() {
        if (this.type === "list" && this.root.editedRecord) {
            return;
        }
        if (this.type === "form" && this.isDirty) {
            return;
        }
        await this.controller.model.load();
    }
}

function useScreenView(controller, type) {
    // the settings are a form too, but no record
    const isSettings = controller.props.resModel === "res.config.settings";
    if (!session.om_ai_assistant || controller.env.inDialog || isSettings) {
        return;
    }
    const assistant = usePlugin(AiAssistantPlugin);
    let leave = () => {};
    onMounted(() => {
        leave = assistant.register(new ScreenView(type, controller));
    });
    onWillUnmount(() => leave());
}

for (const [Controller, type] of [
    [FormController, "form"],
    [ListController, "list"],
    [KanbanController, "list"],
]) {
    patch(Controller.prototype, {
        setup() {
            super.setup(...arguments);
            useScreenView(this, type);
        },
    });
}
