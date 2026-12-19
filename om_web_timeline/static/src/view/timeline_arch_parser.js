import { exprToBoolean } from "@web/core/utils/strings";
import { TIMELINE_SCALES } from "../feed/timeline_utils";

export const TIMELINE_DEFAULT_LIMIT = 40;

export class TimelineArchParser {
    parse(xmlDoc, models, modelName) {
        const fields = models[modelName].fields;
        const known = (name) => (name && name in fields ? name : null);
        const cardFields = [];
        for (const node of xmlDoc.children) {
            if (node.tagName !== "field" || exprToBoolean(node.getAttribute("invisible"), false)) {
                continue;
            }
            const name = node.getAttribute("name");
            if (!(name in fields)) {
                // removed for the groups of the user
                continue;
            }
            cardFields.push({
                name,
                string: node.getAttribute("string") || fields[name].string,
                widget: node.getAttribute("widget") || null,
            });
        }
        const limit = parseInt(xmlDoc.getAttribute("limit"), 10);
        const scale = xmlDoc.getAttribute("scale");
        return {
            string: xmlDoc.getAttribute("string") || "",
            dateField: xmlDoc.getAttribute("date"),
            titleField: known(xmlDoc.getAttribute("title")),
            colorField: known(xmlDoc.getAttribute("color")),
            amountField: known(xmlDoc.getAttribute("amount")),
            icon: xmlDoc.getAttribute("icon") || "history",
            scale: TIMELINE_SCALES.includes(scale) ? scale : "month",
            limit: limit > 0 ? limit : TIMELINE_DEFAULT_LIMIT,
            cardFields,
        };
    }
}
