import { HtmlField, htmlField } from "@html_editor/fields/html_field";
import { registry } from "@web/core/registry";
import { KnowledgeLinkPlugin } from "./knowledge_link_plugin";
import { KnowledgeEmbeddedViewPlugin } from "../embedded_view/embedded_view_plugin";
import {
    embeddedViewEmbedding,
    readonlyEmbeddedViewEmbedding,
} from "../embedded_view/embedded_view";

/**
 * The editor of the articles: the html editor with the links to articles and records, and the embedded views.
 */
export class KnowledgeHtmlField extends HtmlField {
    onChange() {
        super.onChange(...arguments);
        this.props.record.isBodyEdited = true;
    }

    getConfig() {
        const config = super.getConfig();
        config.Plugins = [...config.Plugins, KnowledgeLinkPlugin, KnowledgeEmbeddedViewPlugin];
        if (this.props.embeddedComponents) {
            config.resources.embedded_components = [
                ...(config.resources.embedded_components || []),
                embeddedViewEmbedding,
            ];
        }
        return config;
    }

    getReadonlyConfig() {
        const config = super.getReadonlyConfig();
        if (this.props.embeddedComponents) {
            config.embeddedComponents = [...(config.embeddedComponents || []), readonlyEmbeddedViewEmbedding];
        }
        return config;
    }
}

registry.category("fields").add("om_knowledge_html", {
    ...htmlField,
    component: KnowledgeHtmlField,
});
