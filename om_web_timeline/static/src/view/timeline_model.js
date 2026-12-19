import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { KeepLast } from "@web/core/utils/concurrency";
import { Model } from "@web/model/model";
import { formatMonetary, formatSelection } from "@web/views/fields/formatters";

import {
    badgeClass,
    formatEventDate,
    groupByPeriod,
    parseEventDate,
} from "../feed/timeline_utils";

const formatters = registry.category("formatters");
// groups of the search group by opened at once, the others on click
const OPEN_GROUPS = 10;
const GROUP_LIMIT = 10;

/** Text of a value read with web_search_read, formatted like in a list view. */
export function formatTimelineValue(field, value, record, widget) {
    if (!field) {
        return "";
    }
    switch (field.type) {
        case "many2one":
            return value ? value.display_name || "" : "";
        case "one2many":
        case "many2many":
            return (value || []).map((item) => item.display_name).join(", ");
        case "boolean":
            return value ? _t("Yes") : _t("No");
        case "date":
        case "datetime":
            return formatEventDate(parseEventDate(value, field.type), field.type);
        case "monetary":
            return formatMonetary(value, { field, data: record });
        case "selection":
            return value ? formatSelection(value, { field }) : "";
        case "html":
            return value ? String(value).replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim() : "";
    }
    if (value === false || value === null || value === undefined) {
        return "";
    }
    const formatter = (widget && formatters.get(widget, null)) || formatters.get(field.type, null);
    try {
        return formatter ? String(formatter(value, { field, data: record })) : String(value);
    } catch {
        return String(value);
    }
}

/** Label of a group returned by formatted_read_group. */
function groupLabel(field, value) {
    if (Array.isArray(value)) {
        return value[1] || _t("None");
    }
    if (field?.type === "selection") {
        return Object.fromEntries(field.selection)[value] || _t("None");
    }
    if (field?.type === "boolean") {
        return value ? _t("Yes") : _t("No");
    }
    return value || value === 0 ? String(value) : _t("None");
}

export class TimelineModel extends Model {
    setup(params) {
        this.archInfo = params.archInfo;
        this.resModel = params.resModel;
        this.fields = params.fields;
        this.keepLast = new KeepLast();
        const state = params.state || {};
        this.meta = {
            domain: [],
            context: {},
            groupBy: [],
            scale: state.scale || this.archInfo.scale,
            folded: state.folded || {},
        };
        this.data = { grouped: false, groups: [] };
    }

    exportState() {
        const folded = {};
        for (const group of this.data.groups) {
            folded[group.key] = group.folded;
        }
        return { scale: this.meta.scale, folded };
    }

    hasData() {
        return this.data.groups.some((group) => group.count > 0);
    }

    // -------------------------------------------------------------------------
    // Load
    // -------------------------------------------------------------------------

    async load(params = {}) {
        const meta = { ...this.meta };
        for (const key of ["domain", "context", "groupBy"]) {
            if (key in params) {
                meta[key] = params[key];
            }
        }
        const data = await this.keepLast.add(this.fetchData(meta));
        this.meta = meta;
        this.data = data;
        this.notify();
    }

    get order() {
        return `${this.archInfo.dateField} desc, id desc`;
    }

    get currencyField() {
        const amount = this.fields[this.archInfo.amountField];
        if (amount?.type !== "monetary") {
            return null;
        }
        const name = amount.currency_field || "currency_id";
        return name in this.fields ? name : null;
    }

    getReadSpecification() {
        const { dateField, titleField, colorField, amountField, cardFields } = this.archInfo;
        const names = [dateField, titleField, colorField, amountField, this.currencyField];
        names.push(...cardFields.map((item) => item.name));
        const spec = { display_name: {} };
        for (const name of names) {
            const field = this.fields[name];
            if (!field) {
                continue;
            }
            spec[name] = ["many2one", "one2many", "many2many"].includes(field.type)
                ? { fields: { display_name: {} } }
                : {};
        }
        return spec;
    }

    async fetchData(meta) {
        const groupBy = meta.groupBy.filter((spec) => spec.split(":")[0] in this.fields).slice(0, 1);
        if (!groupBy.length) {
            const group = this.makeGroup("all", "", meta.domain, null, false);
            await this.fetchGroup(group, meta, false, this.archInfo.limit);
            return { grouped: false, groups: [group] };
        }
        const field = this.fields[groupBy[0].split(":")[0]];
        const result = await this.orm.formattedReadGroup(this.resModel, meta.domain, groupBy, ["__count"], {
            context: meta.context,
        });
        const groups = result.map((raw, index) => {
            const value = raw[groupBy[0]];
            const key = JSON.stringify(Array.isArray(value) ? value[0] : value);
            const folded = key in meta.folded ? meta.folded[key] : index >= OPEN_GROUPS;
            return this.makeGroup(key, groupLabel(field, value), raw.__domain, raw.__count, folded);
        });
        await Promise.all(
            groups.filter((group) => !group.folded).map((group) => this.fetchGroup(group, meta, false))
        );
        return { grouped: true, groups };
    }

    makeGroup(key, label, domain, count, folded) {
        return { key, label, domain, count, folded, records: [], loaded: false, loading: false };
    }

    async fetchGroup(group, meta = this.meta, append = false, limit = GROUP_LIMIT) {
        group.loading = true;
        try {
            const result = await this.orm.webSearchRead(this.resModel, group.domain, {
                specification: this.getReadSpecification(),
                order: this.order,
                offset: append ? group.records.length : 0,
                limit: append ? this.archInfo.limit : limit,
                context: meta.context,
            });
            group.records = append ? [...group.records, ...result.records] : result.records;
            group.count = result.length;
            group.loaded = true;
        } finally {
            group.loading = false;
        }
    }

    // -------------------------------------------------------------------------
    // Actions
    // -------------------------------------------------------------------------

    async loadMore(group) {
        group.loading = true;
        this.notify();
        await this.fetchGroup(group, this.meta, true);
        this.notify();
    }

    async toggleGroup(group) {
        group.folded = !group.folded;
        if (!group.folded && !group.loaded) {
            await this.fetchGroup(group);
        }
        this.notify();
    }

    setScale(scale) {
        this.meta.scale = scale;
        this.notify();
    }

    // -------------------------------------------------------------------------
    // Feed
    // -------------------------------------------------------------------------

    hasMore(group) {
        return group.records.length < (group.count || 0);
    }

    toEntry(record) {
        const { dateField, titleField, colorField, amountField, cardFields, icon } = this.archInfo;
        const dateType = this.fields[dateField].type;
        const date = parseEventDate(record[dateField], dateType);
        let title = record.display_name;
        if (titleField) {
            title = formatTimelineValue(this.fields[titleField], record[titleField], record) || title;
        }
        let badge = null;
        if (colorField && record[colorField] !== false && record[colorField] !== null) {
            const field = this.fields[colorField];
            const value = record[colorField];
            const label = formatTimelineValue(field, value, record);
            if (label) {
                badge = { label, cls: badgeClass(field.type === "many2one" ? label : value) };
            }
        }
        let amountText = "";
        if (amountField) {
            const field = this.fields[amountField];
            amountText =
                field.type === "monetary"
                    ? formatMonetary(record[amountField], { field, data: record, currencyField: this.currencyField })
                    : formatTimelineValue(field, record[amountField], record);
        }
        return {
            id: String(record.id),
            resId: record.id,
            date,
            dateText: formatEventDate(date, dateType),
            icon,
            title,
            amountText,
            badge,
            summary: "",
            author: "",
            canOpen: true,
            fields: cardFields
                .map((item) => ({
                    name: item.name,
                    label: item.string,
                    text: formatTimelineValue(this.fields[item.name], record[item.name], record, item.widget),
                }))
                .filter((item) => item.text),
        };
    }

    periodsOf(group) {
        return groupByPeriod(group.records.map((record) => this.toEntry(record)), this.meta.scale);
    }
}
