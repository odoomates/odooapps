import { Component, signal, useProps } from "@odoo/owl";
import { useEmojiPicker } from "@web/core/emoji_picker/emoji_picker";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

/**
 * An emoji as the icon of an article: click it to pick another one.
 */
export class KnowledgeIconField extends Component {
    static template = "om_knowledge.IconField";
    props = useProps({ ...standardFieldProps });

    pickerRef = signal.ref();

    setup() {
        this.emojiPicker = useEmojiPicker(undefined, {
            onSelect: (emoji) => this.props.record.update({ [this.props.name]: emoji }),
        });
    }

    get value() {
        return this.props.record.data[this.props.name] || "";
    }

    get title() {
        return this.props.readonly ? "" : _t("Change the icon");
    }

    openPicker() {
        if (!this.props.readonly) {
            this.emojiPicker.open(this.pickerRef);
        }
    }

    removeIcon() {
        this.props.record.update({ [this.props.name]: false });
    }
}

registry.category("fields").add("om_knowledge_icon", {
    component: KnowledgeIconField,
    displayName: _t("Emoji Icon"),
    supportedTypes: ["char"],
});
