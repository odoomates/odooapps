/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { session } from "@web/session";
import { Many2XAutocomplete } from "@web/views/fields/relational_utils";

function hasClass(option, name) {
    return (option.classList || "").split(" ").includes(name);
}

/**
 * Settings > Theme > No quick create: many2one fields stop offering "Create <typed
 * name>", so a typo cannot add a record. "Create and edit..." stays, where the field
 * allows it, and opens the full form. Many2many tags are not affected.
 */
patch(Many2XAutocomplete.prototype, {
    get omNoQuickCreate() {
        return Boolean(session.om_no_quick_create) && !this.props.isToMany;
    },

    async loadOptionsSource() {
        const options = await super.loadOptionsSource(...arguments);
        if (!this.omNoQuickCreate || !this.props.quickCreate) {
            return options;
        }
        // the list as it is for a field without quick create
        const canCreateEdit =
            "createEdit" in this.activeActions
                ? this.activeActions.createEdit
                : this.activeActions.create;
        const result = options.filter(
            (option) =>
                !hasClass(option, "o_m2o_dropdown_option_create") &&
                !(hasClass(option, "o_m2o_start_typing") && !canCreateEdit)
        );
        const hasRecords = options.some((option) => "value" in option);
        if (
            !hasRecords &&
            !this.activeActions.createEdit &&
            !result.some((option) => hasClass(option, "o_m2o_no_result"))
        ) {
            result.push({
                label: _t("No records"),
                classList: "o_m2o_no_result",
                unselectable: true,
            });
        }
        return result;
    },
});
