/** @odoo-module **/

import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { _lt } from "@web/core/l10n/translation";
import { ModelFieldSelector } from "@web/core/model_field_selector/model_field_selector";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

/**
 * Dotted field path of a model, chosen in the field selector of Odoo. The model is the value of
 * another field of the record (option "model").
 */
export class OmReportLayoutFieldPath extends Component {
    static template = "om_report_layout.FieldPath";
    static components = { ModelFieldSelector };
    static props = { ...standardFieldProps, modelField: { type: String, optional: true } };

    get resModel() {
        return this.props.record.data[this.props.modelField] || "";
    }

    update(path) {
        this.props.update(path || false);
    }
}

OmReportLayoutFieldPath.displayName = _lt("Field path");
OmReportLayoutFieldPath.supportedTypes = ["char"];
OmReportLayoutFieldPath.extractProps = ({ attrs }) => ({ modelField: attrs.options.model });

registry.category("fields").add("om_report_layout_field_path", OmReportLayoutFieldPath);
