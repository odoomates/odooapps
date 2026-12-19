import { deserializeDate, deserializeDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { download } from "@web/core/network/download";
import { registry } from "@web/core/registry";
import { KeepLast } from "@web/core/utils/concurrency";
import { Model } from "@web/model/model";
import { formatFloat, formatMonetary, formatSelection } from "@web/views/fields/formatters";

const formatters = registry.category("formatters");

/** Text of a value read by the server, formatted like in a list view. */
export function formatCompareValue(field, value, record, widget) {
    if (!field) {
        return "";
    }
    switch (field.type) {
        case "one2many":
        case "many2many": {
            if (!value || !value.count) {
                return "";
            }
            const more = value.count - value.names.length;
            const lines = more > 0 ? [...value.names, _t("+%s more", more)] : value.names;
            return lines.join("\n");
        }
        case "many2one":
            return value ? value.display_name || _t("Unnamed") : "";
        case "boolean":
            return value ? _t("Yes") : _t("No");
        case "date":
            return value ? formatters.get("date")(deserializeDate(value)) : "";
        case "datetime":
            return value ? formatters.get("datetime")(deserializeDateTime(value)) : "";
        case "monetary":
            return formatMonetary(value, { field, data: record });
        case "selection":
            return formatSelection(value, { field });
        case "html":
            return value ? String(value).replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim() : "";
    }
    if (value === false || value === null || value === undefined) {
        return field.type === "integer" || field.type === "float" ? formatters.get(field.type)(0, { field }) : "";
    }
    const formatter = (widget && formatters.get(widget, null)) || formatters.get(field.type, null);
    if (!formatter) {
        return String(value);
    }
    try {
        return String(formatter(value, { field, data: record }));
    } catch {
        return String(value);
    }
}

/** Key of a value to find differences: what the user sees, ids for relations. */
function compareKey(field, value, text) {
    if (field && ["one2many", "many2many"].includes(field.type)) {
        return (value?.ids || []).join(",");
    }
    if (field?.type === "many2one") {
        return String(value?.id || "");
    }
    return text;
}

export class CompareModel extends Model {
    setup(params) {
        this.archInfo = params.archInfo;
        this.resModel = params.resModel;
        this.fields = params.fields;
        this.viewId = params.viewId || false;
        this.keepLast = new KeepLast();
        const state = params.state || {};
        this.meta = {
            context: {},
            resIds: state.resIds || null,
            referenceId: state.referenceId || null,
            onlyDifferences: state.onlyDifferences || false,
        };
        this.data = { max: this.archInfo.max, records: [], best: {}, matrices: [] };
    }

    exportState() {
        const { resIds, referenceId, onlyDifferences } = this.meta;
        return { resIds, referenceId, onlyDifferences };
    }

    // -------------------------------------------------------------------------
    // Load
    // -------------------------------------------------------------------------

    async load(params = {}) {
        if (params.context) {
            this.meta.context = params.context;
        }
        if (!this.meta.resIds) {
            const ids = this.meta.context.om_compare_ids;
            this.meta.resIds = Array.isArray(ids)
                ? ids
                : await this.orm.search(this.resModel, params.domain || [], {
                      limit: this.archInfo.max,
                      context: this.meta.context,
                  });
        }
        await this.fetch();
    }

    async fetch() {
        const result = await this.keepLast.add(
            this.orm.call(this.resModel, "get_compare_data", [this.meta.resIds], {
                view_id: this.viewId,
                context: this.meta.context,
            })
        );
        this.data = result;
        // deleted records are left out
        this.meta.resIds = result.records.map((record) => record.id);
        if (!this.meta.resIds.includes(this.meta.referenceId)) {
            this.meta.referenceId = null;
        }
        this.notify();
    }

    // -------------------------------------------------------------------------
    // Actions
    // -------------------------------------------------------------------------

    async removeRecord(resId) {
        this.meta.resIds = this.meta.resIds.filter((id) => id !== resId);
        await this.fetch();
    }

    setReference(resId) {
        this.meta.referenceId = this.meta.referenceId === resId ? null : resId;
        this.notify();
    }

    toggleOnlyDifferences() {
        this.meta.onlyDifferences = !this.meta.onlyDifferences;
        this.notify();
    }

    // -------------------------------------------------------------------------
    // Table
    // -------------------------------------------------------------------------

    get records() {
        return this.data.records;
    }

    get referenceIndex() {
        return this.records.findIndex((record) => record.id === this.meta.referenceId);
    }

    makeRow(id, label, cells, bestIds, kind = "field") {
        const refIndex = this.referenceIndex;
        const differ = new Set(cells.map((cell) => cell.key)).size > 1;
        return {
            id,
            kind,
            label,
            differ,
            cells: cells.map((cell, index) => ({
                ...cell,
                best: bestIds.includes(this.records[index].id),
                reference: index === refIndex,
                changed: refIndex >= 0 && index !== refIndex && cell.key !== cells[refIndex].key,
            })),
        };
    }

    fieldRow(item) {
        const field = this.fields[item.name];
        const cells = this.records.map((record) => {
            const text = formatCompareValue(field, record[item.name], record, item.widget);
            return { text, key: compareKey(field, record[item.name], text) };
        });
        return this.makeRow(item.name, item.string, cells, this.data.best[item.name] || []);
    }

    matrixRows(item) {
        const matrix = this.data.matrices.find((m) => m.key === item.key);
        if (!matrix) {
            return [];
        }
        const rows = [this.makeRow(`${item.key}`, item.string || matrix.string, [], [], "header")];
        for (const row of matrix.rows) {
            const cells = row.cells.map((cell) => {
                const text = cell ? this.formatMatrixCell(matrix, cell) : "";
                return { text, key: text };
            });
            rows.push(this.makeRow(`${item.key}:${row.key}`, row.label, cells, row.best, "matrix"));
        }
        return rows;
    }

    formatMatrixCell(matrix, cell) {
        if (matrix.type === "monetary") {
            return formatMonetary(cell.value, {
                currencyId: cell.currency_id || undefined,
                digits: matrix.digits || undefined,
            });
        }
        if (matrix.type === "float") {
            return formatFloat(cell.value, { digits: matrix.digits || undefined });
        }
        if (matrix.type === "integer") {
            return formatters.get("integer")(cell.value);
        }
        return String(cell.value ?? "");
    }

    /**
     * Sections of rows shown by the renderer and exported: one row per field, a header row and a
     * row per value for each matrix. Rows without differences are left out when only the
     * differences are shown, sections without row too.
     */
    getTable() {
        const sections = [];
        for (const section of this.archInfo.sections) {
            let rows = [];
            for (const item of section.items) {
                if (item.type === "field") {
                    rows.push(this.fieldRow(item));
                } else {
                    rows.push(...this.matrixRows(item));
                }
            }
            if (this.meta.onlyDifferences) {
                rows = rows.filter((row) => row.kind === "header" || row.differ);
                rows = rows.filter(
                    (row, index) => row.kind !== "header" || rows[index + 1]?.kind === "matrix"
                );
            }
            if (rows.length) {
                sections.push({ id: section.id, title: section.title, rows });
            }
        }
        return sections;
    }

    // -------------------------------------------------------------------------
    // Export
    // -------------------------------------------------------------------------

    exportTable(title) {
        const sections = this.getTable().map((section) => ({
            title: section.title,
            rows: section.rows.map((row) => ({
                label: row.label,
                cells: row.cells.map((cell) => cell.text),
                diff: this.archInfo.highlight && row.differ,
                best: row.cells.map((cell, index) => (cell.best ? index : -1)).filter((i) => i >= 0),
            })),
        }));
        return {
            title: title || this.archInfo.string || _t("Comparison"),
            columns: this.records.map((record) => record.display_name || ""),
            sections,
        };
    }

    async downloadXlsx(title) {
        const table = this.exportTable(title);
        await download({
            url: "/om_web_compare/export_xlsx",
            data: { data: new Blob([JSON.stringify(table)], { type: "application/json" }) },
        });
    }
}
