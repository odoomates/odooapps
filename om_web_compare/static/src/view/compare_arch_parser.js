import { exprToBoolean } from "@web/core/utils/strings";

export const COMPARE_DEFAULT_MAX = 6;
export const COMPARE_MAX = 10;

/** Key of a matrix, the same as the one given by the server with its rows. */
export function matrixKey(field, row, value) {
    return `${field}:${row}:${value}`;
}

export class CompareArchParser {
    parse(xmlDoc, models, modelName) {
        const fields = models[modelName].fields;
        const sections = [];
        let loose = null;
        const isVisible = (node) => !exprToBoolean(node.getAttribute("invisible"), false);
        const parseItem = (node) => {
            if (!isVisible(node)) {
                return null;
            }
            if (node.tagName === "field") {
                const name = node.getAttribute("name");
                if (!(name in fields)) {
                    // removed for the groups of the user
                    return null;
                }
                return {
                    type: "field",
                    name,
                    string: node.getAttribute("string") || fields[name].string,
                    best: node.getAttribute("best") || null,
                    widget: node.getAttribute("widget") || null,
                };
            }
            if (node.tagName === "matrix") {
                return {
                    type: "matrix",
                    key: matrixKey(
                        node.getAttribute("field"),
                        node.getAttribute("row"),
                        node.getAttribute("value")
                    ),
                    string: node.getAttribute("string") || "",
                    best: node.getAttribute("best") || null,
                };
            }
            return null;
        };
        for (const child of xmlDoc.children) {
            if (child.tagName === "group") {
                loose = null;
                if (!isVisible(child)) {
                    continue;
                }
                const items = [...child.children].map(parseItem).filter(Boolean);
                sections.push({
                    id: `s${sections.length}`,
                    title: child.getAttribute("string") || "",
                    items,
                });
                continue;
            }
            const item = parseItem(child);
            if (!item) {
                continue;
            }
            if (!loose) {
                loose = { id: `s${sections.length}`, title: "", items: [] };
                sections.push(loose);
            }
            loose.items.push(item);
        }
        const max = parseInt(xmlDoc.getAttribute("max"), 10);
        const imageField = xmlDoc.getAttribute("image");
        return {
            string: xmlDoc.getAttribute("string") || "",
            highlight: exprToBoolean(xmlDoc.getAttribute("highlight"), true),
            max: max >= 2 ? Math.min(max, COMPARE_MAX) : COMPARE_DEFAULT_MAX,
            imageField: imageField && imageField in fields ? imageField : null,
            sections,
        };
    }
}
