import { exprToBoolean } from "@web/core/utils/strings";
import { Field } from "@web/views/fields/field";
import { processButton } from "@web/views/utils";

/** Keys of the review view itself: the buttons of a view cannot take them. */
export const REVIEW_KEYS = ["j", "k", "e", "z", "?"];

export class ReviewArchParser {
    parse(xmlDoc, models, modelName) {
        const fields = models[modelName].fields;
        const fieldNodes = {};
        const items = [];
        const buttons = [];
        const addField = (node, shown) => {
            const name = node.getAttribute("name");
            if (!(name in fields)) {
                // removed for the groups of the user
                return null;
            }
            if (fields[name].type === "many2many" && !node.getAttribute("widget")) {
                node.setAttribute("widget", "many2many_tags");
            }
            const editable = exprToBoolean(node.getAttribute("editable"), false);
            if (!editable) {
                node.setAttribute("readonly", "True");
            }
            const fieldInfo = Field.parseFieldNode(node, models, modelName, "form");
            const id = `${name}_${Object.keys(fieldNodes).length}`;
            fieldNodes[id] = fieldInfo;
            if (shown) {
                items.push({
                    id,
                    name,
                    string: node.getAttribute("string") || fields[name].string,
                    help: node.getAttribute("help") || fields[name].help || "",
                    editable,
                });
            }
            return id;
        };
        for (const node of xmlDoc.children) {
            if (node.tagName === "field") {
                addField(node, node.getAttribute("invisible") !== "1" && node.getAttribute("invisible") !== "True");
            } else if (node.tagName === "button") {
                const button = processButton(node);
                const hotkey = node.getAttribute("hotkey") || "";
                delete button.attrs.hotkey;
                delete button.attrs.access;
                buttons.push({ ...button, id: `button_${buttons.length}`, hotkey });
            }
        }
        const fieldOf = (attribute) => {
            const name = xmlDoc.getAttribute(attribute);
            if (!name || !(name in fields)) {
                return null;
            }
            const node = xmlDoc.ownerDocument.createElement("field");
            node.setAttribute("name", name);
            return addField(node, false);
        };
        return {
            string: xmlDoc.getAttribute("string") || "",
            canEdit: exprToBoolean(xmlDoc.getAttribute("edit"), true),
            attachment: exprToBoolean(xmlDoc.getAttribute("attachment"), false),
            titleId: fieldOf("title"),
            subtitleId: fieldOf("subtitle"),
            fieldNodes,
            items,
            buttons,
        };
    }
}
