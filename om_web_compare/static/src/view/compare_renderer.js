import { Component, useProps } from "@odoo/owl";

import { _t } from "@web/core/l10n/translation";
import { imageUrl } from "@web/core/utils/urls";

/**
 * Records side by side: one column per record, one row per field, in the sections of the view.
 * The first column (field names) and the header (records) stay visible while scrolling.
 */
export class CompareRenderer extends Component {
    static template = "om_web_compare.CompareRenderer";

    props = useProps(["model", "archInfo", "openRecord"]);

    get model() {
        return this.props.model;
    }

    get records() {
        return this.model.records;
    }

    get canRemove() {
        return this.records.length > 2;
    }

    get emptyText() {
        return _t("Select 2 to %s records in a list, then choose Compare in its Actions menu.", this.model.data.max);
    }

    imageSrc(record) {
        return imageUrl(this.model.resModel, record.id, this.props.archInfo.imageField);
    }

    isReference(record) {
        return this.model.meta.referenceId === record.id;
    }

    referenceTitle(record) {
        return this.isReference(record)
            ? _t("Stop comparing with this record")
            : _t("Compare the others with this record");
    }

    rowClass(row) {
        const highlight = this.props.archInfo.highlight;
        return {
            o_compare_matrix_header: row.kind === "header",
            o_compare_matrix_row: row.kind === "matrix",
            o_compare_diff: highlight && row.differ && this.model.meta.referenceId === null,
        };
    }

    cellClass(cell) {
        const highlight = this.props.archInfo.highlight;
        return {
            o_compare_best: cell.best,
            o_compare_reference: cell.reference,
            o_compare_changed: highlight && cell.changed,
        };
    }
}
