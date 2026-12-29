/** @odoo-module **/

import { session } from "@web/session";
import relationalFields from "web.relational_fields";

const { FieldMany2One, ListFieldMany2One } = relationalFields;

/**
 * Settings > Theme > No quick create: many2one fields stop offering "Create <typed
 * name>", so a typo cannot add a record. "Create and edit..." stays, where the field
 * allows it, and opens the full form. Many2many tags are not affected.
 *
 * Leaving the field with a name that matches nothing does not offer to create it
 * either: the field goes back to its value, as it does where creating is not allowed.
 */
function noQuickCreate(widget) {
    return Boolean(session.om_no_quick_create) && widget.field && !["many2many", "one2many"].includes(widget.field.type);
}

/** Runs `fn` as if the field could not create records. */
function withoutCreate(widget, fn) {
    if (!noQuickCreate(widget)) {
        return fn();
    }
    const canCreate = widget.can_create;
    widget.can_create = false;
    try {
        return fn();
    } finally {
        widget.can_create = canCreate;
    }
}

FieldMany2One.include({
    init() {
        this._super(...arguments);
        if (noQuickCreate(this)) {
            // a copy: the options object is shared with the other fields of the view
            this.nodeOptions = Object.assign({}, this.nodeOptions, { no_quick_create: true });
        }
    },

    _onInputFocusout() {
        return withoutCreate(this, () => this._super(...arguments));
    },
});

ListFieldMany2One.include({
    _onInputFocusout() {
        return withoutCreate(this, () => this._super(...arguments));
    },
});
