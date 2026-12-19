import { _t } from "@web/core/l10n/translation";
import { user } from "@web/core/user";
import { KeepLast } from "@web/core/utils/concurrency";
import { Model } from "@web/model/model";

/** Colours of the shapes, one per value of the colour field. */
export const PLAN_COLORS = [
    "#714B67",
    "#0284C7",
    "#E9A23B",
    "#059669",
    "#DC6965",
    "#6D28D9",
    "#0D9488",
    "#B45309",
    "#DB2777",
    "#4D7C0F",
    "#1D4ED8",
    "#78716C",
];
const NO_COLOR = "#714B67";

/** Keeps a position inside the plan, in percent, rounded as stored. */
export function clampBox({ x, y, w, h }) {
    const round = (value) => Math.round(value * 100) / 100;
    w = round(Math.min(Math.max(w, 1), 100));
    h = round(Math.min(Math.max(h, 1), 100));
    x = round(Math.min(Math.max(x, 0), 100 - w));
    y = round(Math.min(Math.max(y, 0), 100 - h));
    return { x, y, w, h };
}

export class PlanModel extends Model {
    static services = ["notification"];

    setup(params, services) {
        this.archInfo = params.archInfo;
        this.resModel = params.resModel;
        this.fields = params.fields;
        this.notification = services.notification;
        this.keepLast = new KeepLast();
        const colorFields = this.archInfo.colorFields.map((field) => field.name);
        const colorField = params.state?.colorField;
        this.meta = {
            domain: [],
            context: {},
            planId: params.state?.planId || null,
            colorField: colorFields.includes(colorField) ? colorField : colorFields[0] || null,
        };
        this.canWrite = false;
        this.images = {};
        this.data = this.emptyData();
    }

    emptyData() {
        return {
            plans: [],
            plan: null,
            image: false,
            records: [],
            unplaced: [],
            unplacedLength: 0,
            legend: [],
        };
    }

    exportState() {
        return { planId: this.meta.planId, colorField: this.meta.colorField };
    }

    // -------------------------------------------------------------------------
    // Load
    // -------------------------------------------------------------------------

    async load(params = {}) {
        const meta = { ...this.meta };
        for (const key of ["domain", "context", "planId", "colorField"]) {
            if (key in params) {
                meta[key] = params[key];
            }
        }
        if (!meta.planId && meta.context?.om_plan_id) {
            meta.planId = meta.context.om_plan_id;
        }
        if (!this.accessChecked) {
            this.canWrite =
                this.archInfo.editable && (await user.checkAccessRight(this.resModel, "write"));
            this.accessChecked = true;
        }
        const data = await this.keepLast.add(this.fetchData(meta));
        meta.planId = data.plan?.id || null;
        this.meta = meta;
        this.data = data;
        this.notify();
    }

    getReadSpecification() {
        const spec = {};
        for (const fieldName of this.archInfo.fieldNames) {
            const field = this.fields[fieldName];
            if (!field) {
                continue;
            }
            if (["many2one", "many2many", "one2many"].includes(field.type)) {
                spec[fieldName] = { fields: { display_name: {} } };
            } else {
                spec[fieldName] = {};
            }
        }
        return spec;
    }

    async fetchData(meta) {
        const result = await this.orm.call(
            this.resModel,
            "get_plan_view_data",
            [meta.domain, meta.planId || false, this.getReadSpecification()],
            { context: meta.context }
        );
        const data = this.emptyData();
        data.plans = result.plans;
        data.plan = result.plan || null;
        data.unplacedLength = result.unplaced_length;
        if (!data.plan) {
            return data;
        }
        const key = data.plan.image_key;
        if (key && !(key in this.images)) {
            this.images[key] = await this.orm.call("om.web.plan", "get_plan_image", [[data.plan.id]], {
                context: meta.context,
            });
        }
        data.image = (key && this.images[key]) || false;
        const matching = new Set(result.matching_ids);
        const colorField = meta.colorField;
        const colors = this.makeColors(colorField, [...result.records, ...result.unplaced]);
        data.records = result.records.map((raw) =>
            this.makeRecord(raw, colorField, colors, matching.has(raw.id))
        );
        data.unplaced = result.unplaced.map((raw) => this.makeRecord(raw, colorField, colors, true));
        // values without record on the plan are left out of the legend
        data.legend = colors.legend
            .map((item) => ({
                ...item,
                count: data.records.filter((record) => record.colorKey === item.key).length,
            }))
            .filter((item) => item.count);
        return data;
    }

    makeRecord(raw, colorField, colors, matching) {
        const { labelField } = this.archInfo;
        const colorKey = this.colorKey(raw, colorField);
        let label = raw.display_name || "";
        if (labelField) {
            const value = raw[labelField];
            label = value && typeof value === "object" ? value.display_name : value;
            label = label === false || label === null || label === undefined ? "" : String(label);
        }
        return {
            id: raw.id,
            raw,
            displayName: raw.display_name || "",
            label,
            matching,
            colorKey,
            color: colors.byKey[colorKey] || NO_COLOR,
            box: { x: raw.plan_x, y: raw.plan_y, w: raw.plan_width, h: raw.plan_height },
            shape: raw.plan_shape || "rectangle",
        };
    }

    /** Key of the colour of a record: the value of the colour field as a string. */
    colorKey(raw, fieldName) {
        if (!fieldName) {
            return "";
        }
        const value = raw[fieldName];
        if (value && typeof value === "object") {
            return value.display_name || String(value.id);
        }
        return value === null || value === undefined ? "false" : String(value);
    }

    /**
     * Colour of each value of the colour field: the color_map of the view when it names the value,
     * else the next colour of the palette. Selections and booleans list all their values in their
     * order, many2one fields the values of the records.
     */
    makeColors(fieldName, raws) {
        const byKey = {};
        const legend = [];
        if (!fieldName) {
            return { byKey, legend };
        }
        const field = this.fields[fieldName];
        let entries;
        if (field.type === "selection") {
            entries = field.selection.map(([value, label]) => [String(value), label]);
            if (raws.some((raw) => !raw[fieldName])) {
                entries.push(["false", _t("None")]);
            }
        } else if (field.type === "boolean") {
            entries = [
                ["true", _t("Yes")],
                ["false", _t("No")],
            ];
        } else {
            const names = new Set(raws.map((raw) => this.colorKey(raw, fieldName)));
            const hasNone = names.delete("false");
            entries = [...names].sort((a, b) => a.localeCompare(b)).map((name) => [name, name]);
            if (hasNone) {
                entries.push(["false", _t("None")]);
            }
        }
        const colorMap = this.archInfo.colorMap;
        entries.forEach(([key, label], index) => {
            const color = colorMap[key] || PLAN_COLORS[index % PLAN_COLORS.length];
            byKey[key] = color;
            legend.push({ key, label, color });
        });
        return { byKey, legend };
    }

    // -------------------------------------------------------------------------
    // Actions
    // -------------------------------------------------------------------------

    async selectPlan(planId) {
        await this.load({ planId });
    }

    async selectColorField(colorField) {
        await this.load({ colorField });
    }

    /**
     * Save the position of a record on the current plan.
     *
     * @param {Object} record
     * @param {Object} box x, y, w, h in percent of the plan
     * @param {Object} [extra] other values to write
     */
    async savePosition(record, box, extra = {}) {
        const { x, y, w, h } = clampBox(box);
        record.box = { x, y, w, h };
        this.notify();
        await this.write(record, {
            plan_id: this.data.plan.id,
            plan_x: x,
            plan_y: y,
            plan_width: w,
            plan_height: h,
            ...extra,
        });
    }

    async place(record, centerX, centerY) {
        const { defaultWidth: w, defaultHeight: h, defaultShape } = this.archInfo;
        await this.savePosition(record, { x: centerX - w / 2, y: centerY - h / 2, w, h }, {
            plan_shape: defaultShape,
        });
    }

    async setShape(record, shape) {
        await this.write(record, { plan_shape: shape });
    }

    async removeFromPlan(record) {
        await this.write(record, { plan_id: false });
    }

    async write(record, values) {
        try {
            await this.orm.write(this.resModel, [record.id], values, { context: this.meta.context });
        } finally {
            await this.load();
        }
    }
}
