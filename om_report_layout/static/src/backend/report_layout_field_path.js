/** @odoo-module **/

import AbstractField from "web.AbstractField";
import { _lt } from "web.core";
import fieldRegistry from "web.field_registry";
import ModelFieldSelector from "web.ModelFieldSelector";

/**
 * Dotted field path of a model, chosen in the field selector of Odoo. The model is the value of
 * another field of the record (option "model").
 */
export const OmReportLayoutFieldPath = AbstractField.extend({
    description: _lt("Field path"),
    className: "o_om_rl_field_path",
    supportedFieldTypes: ["char"],
    custom_events: Object.assign({}, AbstractField.prototype.custom_events, {
        field_chain_changed: "_onFieldChainChanged",
    }),

    /**
     * The selector is built again only when the model, the path or the mode changes, so that its
     * popover stays open while the record changes.
     *
     * @override
     */
    _render() {
        const resModel = this.record.data[this.nodeOptions.model] || "";
        const key = [resModel, this.value || "", this.mode].join("\u0000");
        if (key === this.renderedKey) {
            return Promise.resolve();
        }
        this.renderedKey = key;
        if (this.selector) {
            this.selector.destroy();
            this.selector = null;
        }
        this.$el.empty();
        if (!resModel) {
            return Promise.resolve();
        }
        this.selector = new ModelFieldSelector(this, resModel, this.value ? this.value.split(".") : [], {
            readonly: this.mode === "readonly",
        });
        return this.selector.appendTo(this.$el);
    },

    /**
     * @private
     * @param {OdooEvent} ev
     */
    _onFieldChainChanged(ev) {
        ev.stopPropagation();
        this._setValue(ev.data.chain.join(".") || false);
    },
});

fieldRegistry.add("om_report_layout_field_path", OmReportLayoutFieldPath);
