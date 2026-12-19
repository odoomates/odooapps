import { exprToBoolean } from "@web/core/utils/strings";

export const DEFAULT_SIZE = 8;

/** Colours of the color_map attribute given by name. */
export const NAMED_COLORS = {
    primary: "#714B67",
    success: "#059669",
    info: "#0284C7",
    warning: "#E9A23B",
    danger: "#DC2626",
    muted: "#9CA3AF",
};

export class PlanParseArchError extends Error {}

function parseSize(value) {
    const number = parseFloat(value);
    return number > 0 && number <= 100 ? number : DEFAULT_SIZE;
}

export class PlanArchParser {
    parse(xmlDoc, models, modelName) {
        const fields = models[modelName].fields;
        for (const name of ["plan_id", "plan_x", "plan_y", "plan_width", "plan_height", "plan_shape"]) {
            if (!(name in fields)) {
                throw new PlanParseArchError(`The records of ${modelName} cannot be placed on a floor plan.`);
            }
        }
        const colorFields = (xmlDoc.getAttribute("color") || "")
            .split(",")
            .map((name) => name.trim())
            .filter(Boolean);
        for (const name of colorFields) {
            if (!(name in fields)) {
                throw new PlanParseArchError(`Field "${name}" of the floor plan view does not exist.`);
            }
        }
        const labelField = xmlDoc.getAttribute("label") || null;
        const fieldNames = new Set(["display_name", "plan_x", "plan_y", "plan_width", "plan_height", "plan_shape"]);
        for (const name of colorFields) {
            fieldNames.add(name);
        }
        if (labelField && labelField in fields) {
            fieldNames.add(labelField);
        }
        const colorMap = {};
        for (const item of (xmlDoc.getAttribute("color_map") || "").split(",")) {
            const index = item.indexOf(":");
            if (index > 0) {
                const css = item.slice(index + 1).trim();
                colorMap[item.slice(0, index).trim()] = NAMED_COLORS[css] || css;
            }
        }
        const popoverFields = [];
        for (const child of xmlDoc.children) {
            if (child.tagName !== "field") {
                continue;
            }
            const name = child.getAttribute("name");
            if (!(name in fields) || exprToBoolean(child.getAttribute("invisible"), false)) {
                continue;
            }
            fieldNames.add(name);
            popoverFields.push({ name, string: child.getAttribute("string") || fields[name].string });
        }
        const shape = xmlDoc.getAttribute("default_shape");
        return {
            string: xmlDoc.getAttribute("string") || "",
            colorFields: colorFields.map((name) => ({ name, string: fields[name].string })),
            colorMap,
            labelField: labelField && labelField in fields ? labelField : null,
            popoverFields,
            fieldNames: [...fieldNames],
            defaultWidth: parseSize(xmlDoc.getAttribute("default_width")),
            defaultHeight: parseSize(xmlDoc.getAttribute("default_height")),
            defaultShape: shape === "circle" ? "circle" : "rectangle",
            editable: exprToBoolean(xmlDoc.getAttribute("edit"), true),
        };
    }
}
