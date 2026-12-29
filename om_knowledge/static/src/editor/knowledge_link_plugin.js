import { isHtmlContentSupported } from "@html_editor/core/selection_plugin";
import { Plugin } from "@html_editor/plugin";
import { withSequence } from "@html_editor/utils/resource";
import { _t } from "@web/core/l10n/translation";
import { SelectCreateDialog } from "@web/views/view_dialogs/select_create_dialog";
import { KnowledgeRecordLinkDialog } from "./record_link_dialog";

const ARTICLE_MODEL = "om.knowledge.article";

/**
 * The / commands that link the text to another article, or to a record of any app.
 */
export class KnowledgeLinkPlugin extends Plugin {
    static id = "omKnowledgeLink";
    static dependencies = ["link", "selection", "history"];
    /** @type {import("plugins").EditorResources} */
    resources = {
        user_commands: [
            {
                id: "omKnowledgeInsertArticleLink",
                title: _t("Article"),
                description: _t("Link to another article"),
                icon: "fa-file-text-o",
                run: this.insertArticleLink.bind(this),
                isAvailable: isHtmlContentSupported,
            },
            {
                id: "omKnowledgeInsertRecordLink",
                title: _t("Record"),
                description: _t("Link to a record of any app"),
                icon: "fa-link",
                run: this.insertRecordLink.bind(this),
                isAvailable: isHtmlContentSupported,
            },
        ],
        powerbox_categories: withSequence(45, { id: "om_knowledge", name: _t("Knowledge") }),
        powerbox_items: [
            { categoryId: "om_knowledge", commandId: "omKnowledgeInsertArticleLink" },
            { categoryId: "om_knowledge", commandId: "omKnowledgeInsertRecordLink" },
        ],
    };

    insertArticleLink() {
        const recordInfo = this.config.getRecordInfo?.() || {};
        this.selectRecord(ARTICLE_MODEL, _t("Link to an Article"), {
            domain: recordInfo.resId ? [["id", "!=", recordInfo.resId]] : [],
            label: (record) => [record.icon, record.display_name].filter(Boolean).join(" "),
            urlPath: "knowledge",
            fields: ["display_name", "icon"],
        });
    }

    insertRecordLink() {
        this.services.dialog.add(KnowledgeRecordLinkDialog, {
            onSelectModel: (model) => {
                this.selectRecord(model.model, _t("Link to: %s", model.name), {
                    urlPath: model.model,
                });
            },
        });
    }

    /**
     * Pick a record and link the text to it.
     */
    selectRecord(resModel, title, { domain = [], label, urlPath, fields = ["display_name"] }) {
        const selection = this.dependencies.selection.getEditableSelection();
        this.services.dialog.add(SelectCreateDialog, {
            resModel,
            title,
            domain,
            multiSelect: false,
            noCreate: true,
            onSelected: async ([resId]) => {
                const [record] = await this.services.orm.read(resModel, [resId], fields);
                if (!record) {
                    return;
                }
                this.dependencies.selection.setSelection(selection);
                const text = label ? label(record) : record.display_name;
                this.dependencies.link.insertLink(`/odoo/${urlPath}/${resId}`, text);
                this.dependencies.selection.focusEditable();
            },
        });
    }
}
