import { BuilderAction } from "@html_builder/core/builder_action";
import { BaseOptionComponent } from "@html_builder/core/utils";
import { Plugin } from "@html_editor/plugin";
import { registry } from "@web/core/registry";

class OmAppointmentOption extends BaseOptionComponent {
    static template = "om_appointment_website.AppointmentOption";
    static selector = ".s_om_appointment";
}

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
        builder_options: [OmAppointmentOption],
        builder_actions: { OmAppointmentTypeAction },
    };
}

registry.category("website-plugins").add(OmAppointmentOptionPlugin.id, OmAppointmentOptionPlugin);
