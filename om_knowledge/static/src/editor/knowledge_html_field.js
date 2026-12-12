import { HtmlField, htmlField } from "@html_editor/fields/html_field";
import { registry } from "@web/core/registry";
import { KnowledgeLinkPlugin } from "./knowledge_link_plugin";

/**
 * The editor of the articles: the html editor with the links to articles and records.
 */
export class KnowledgeHtmlField extends HtmlField {
    getConfig() {
        const config = super.getConfig();
        config.Plugins = [...config.Plugins, KnowledgeLinkPlugin];
        return config;
    }
}

registry.category("fields").add("om_knowledge_html", {
    ...htmlField,
    component: KnowledgeHtmlField,
});
