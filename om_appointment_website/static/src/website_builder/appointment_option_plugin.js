import { BuilderAction } from "@html_builder/core/builder_action";
import { Plugin } from "@html_editor/plugin";
import { registry } from "@web/core/registry";

class OmAppointmentTypeAction extends BuilderAction {
    static id = "omAppointmentType";

    apply({ editingElement, value }) {
        editingElement.dataset.typeId = JSON.parse(value).id;
    }
    clean({ editingElement }) {
        delete editingElement.dataset.typeId;
    }
    getValue({ editingElement }) {
        const typeId = parseInt(editingElement.dataset.typeId);
        return typeId ? JSON.stringify({ id: typeId }) : undefined;
    }
}

class OmAppointmentOptionPlugin extends Plugin {
    static id = "omAppointmentOption";
    resources = {
        builder_actions: { OmAppointmentTypeAction },
    };
}

registry.category("website-plugins").add(OmAppointmentOptionPlugin.id, OmAppointmentOptionPlugin);
