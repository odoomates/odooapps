import { Component, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

const KEY_NAMES = {
    " ": _t("Space"),
    ArrowRight: "→",
    ArrowLeft: "←",
    ArrowDown: "↓",
    ArrowUp: "↑",
};
// they belong to the browser, or are only a part of a key
const NOT_A_KEY = new Set([
    "Alt", "AltGraph", "CapsLock", "Control", "Dead", "Escape", "Meta", "Process", "Shift", "Tab", "Unidentified",
]);

export function keyName(key) {
    return String(KEY_NAMES[key] || (key.length === 1 ? key.toUpperCase() : key));
}

/** The action of a key press, given the keys of the screen; nothing while somebody types or a dialog is open. */
export function keyAction(ev, keys) {
    if (!keys || ev.ctrlKey || ev.altKey || ev.metaKey || ev.isComposing || !ev.key) {
        return;
    }
    if (ev.target.closest?.("input, textarea, select, [contenteditable='true'], .modal")) {
        return;
    }
    const pressed = ev.key.toLowerCase();
    return Object.keys(keys).find((action) => keys[action].toLowerCase() === pressed);
}

/** Set a key by pressing it. */
export class KitchenKeyField extends Component {
    static template = "om_pos_kitchen.KeyField";

    props = useProps({ ...standardFieldProps, placeholder: standardFieldProps.id });

    get value() {
        const key = this.props.record.data[this.props.name];
        return key ? keyName(key) : "";
    }

    onKeydown(ev) {
        if (NOT_A_KEY.has(ev.key) || ev.ctrlKey || ev.altKey || ev.metaKey) {
            return;
        }
        ev.preventDefault();
        ev.stopPropagation();
        this.props.record.update({ [this.props.name]: ev.key });
    }

    clear() {
        this.props.record.update({ [this.props.name]: false });
    }
}

registry.category("fields").add("om_kitchen_key", {
    component: KitchenKeyField,
    supportedTypes: ["char"],
    extractProps: ({ placeholder }, dynamicInfo) => ({ placeholder, readonly: dynamicInfo.readonly }),
});
