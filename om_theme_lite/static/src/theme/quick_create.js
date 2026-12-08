import { patch } from "@web/core/utils/patch";
import { session } from "@web/session";
import { Many2XAutocomplete } from "@web/views/fields/relational_utils";

/**
 * Settings > Theme > No quick create: many2one fields stop offering "Create <typed
 * name>", so a typo cannot add a record. "Create and edit..." stays, where the field
 * allows it, and opens the full form. Many2many tags are not affected.
 */
patch(Many2XAutocomplete.prototype, {
    get omNoQuickCreate() {
        return Boolean(session.om_no_quick_create) && !this.props.isToMany;
    },

    addCreateSuggestion() {
        return this.omNoQuickCreate ? false : super.addCreateSuggestion(...arguments);
    },

    addNoRecordsSuggestion() {
        if (this.omNoQuickCreate) {
            return !this.activeActions.createEdit;
        }
        return super.addNoRecordsSuggestion(...arguments);
    },
});
