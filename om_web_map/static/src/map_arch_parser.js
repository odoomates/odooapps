import { exprToBoolean } from "@web/core/utils/strings";
import { stringToOrderBy } from "@web/search/utils/order_by";

export const DEFAULT_MAP_LIMIT = 80;

export class MapParseArchError extends Error {}

export class MapArchParser {
    parse(xmlDoc, models, modelName) {
        const fields = models[modelName].fields;
        const partnerField = xmlDoc.getAttribute("res_partner");
        if (!partnerField) {
            throw new MapParseArchError(`Map view must define the "res_partner" attribute.`);
        }
        if (partnerField !== "id" && !(partnerField in fields)) {
            throw new MapParseArchError(
                `Field "${partnerField}" of the map view does not exist on ${modelName}.`
            );
        }
        const fieldNames = new Set(["display_name"]);
        if (partnerField !== "id") {
            fieldNames.add(partnerField);
        }
        const popupFields = [];
        for (const child of xmlDoc.children) {
            if (child.tagName !== "field") {
                continue;
            }
            const name = child.getAttribute("name");
            if (!(name in fields) || exprToBoolean(child.getAttribute("invisible"), false)) {
                continue;
            }
            fieldNames.add(name);
            popupFields.push({ name, string: child.getAttribute("string") || fields[name].string });
        }
        const limit = parseInt(xmlDoc.getAttribute("limit"), 10);
        return {
            string: xmlDoc.getAttribute("string") || "",
            partnerField,
            popupFields,
            fieldNames: [...fieldNames],
            defaultOrder: stringToOrderBy(xmlDoc.getAttribute("default_order") || null),
            limit: limit > 0 ? limit : DEFAULT_MAP_LIMIT,
            routing: exprToBoolean(xmlDoc.getAttribute("routing"), false),
            hideName: exprToBoolean(xmlDoc.getAttribute("hide_name"), false),
            hideAddress: exprToBoolean(xmlDoc.getAttribute("hide_address"), false),
            panelTitle: xmlDoc.getAttribute("panel_title") || "",
        };
    }
}
