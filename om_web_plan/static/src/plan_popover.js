import { Component, useProps } from "@odoo/owl";

import { _t } from "@web/core/l10n/translation";
import {
    deserializeDate,
    deserializeDateTime,
    formatDate,
    formatDateTime,
} from "@web/core/l10n/dates";
import { formatFloat, formatInteger } from "@web/views/fields/formatters";

/** Fields of the view of a shape, with Open and, in edit mode, the shape and remove actions. */
export class PlanPopover extends Component {
    static template = "om_web_plan.PlanPopover";

    props = useProps(["close", "model", "record", "editMode", "openRecord"]);

    get lines() {
        const { model, record } = this.props;
        const lines = [];
        for (const field of model.archInfo.popoverFields) {
            const value = this.formatValue(field.name, record.raw[field.name]);
            if (value !== "") {
                lines.push({ name: field.name, label: field.string, value });
            }
        }
        return lines;
    }

    formatValue(fieldName, value) {
        const field = this.props.model.fields[fieldName];
        if (!field || value === false || value === null || value === undefined) {
            return field?.type === "boolean" ? _t("No") : "";
        }
        switch (field.type) {
            case "many2one":
                return value.display_name || "";
            case "many2many":
            case "one2many":
                return value.map((item) => item.display_name).join(", ");
            case "selection":
                return (field.selection.find((option) => option[0] === value) || [])[1] || value;
            case "boolean":
                return _t("Yes");
            case "date":
                return formatDate(deserializeDate(value));
            case "datetime":
                return formatDateTime(deserializeDateTime(value));
            case "integer":
                return formatInteger(value);
            case "float":
            case "monetary":
                return formatFloat(value, { digits: field.digits });
            case "html":
            case "binary":
                return "";
            default:
                return String(value);
        }
    }

    open() {
        this.props.close();
        this.props.openRecord(this.props.record);
    }

    async toggleShape() {
        const { model, record } = this.props;
        this.props.close();
        await model.setShape(record, record.shape === "circle" ? "rectangle" : "circle");
    }

    async remove() {
        const { model, record } = this.props;
        this.props.close();
        await model.removeFromPlan(record);
    }
}
