import { Component, markup, t, useProps } from "@odoo/owl";
import { HistoryDialog } from "@html_editor/components/history_dialog/history_dialog";
import { getHtmlFieldMetadata, setHtmlFieldMetadata } from "@html_editor/fields/html_field";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

const CATEGORY_INFO = {
    workspace: { icon: "apartment", label: _t("Workspace") },
    shared: { icon: "group", label: _t("Shared") },
    private: { icon: "lock", label: _t("Private") },
};

/**
 * Open the version history of the body of the article, to compare and restore an older version.
 *
 * @param {Object} env
 * @param {import("@web/model/relational_model/record").Record} record
 */
export async function openArticleHistory(env, record) {
    const { dialog, notification } = env.services;
    if (await record.isDirty()) {
        await record.save();
    }
    const historyMetadata = record.data.html_field_history_metadata?.body;
    if (!historyMetadata?.length) {
        notification.add(_t("This article has no older version yet."));
        return;
    }
    dialog.add(HistoryDialog, {
        title: _t("Version History"),
        noContentHelper: markup`<span class="text-muted fst-italic">${_t(
            "The article was empty at the time."
        )}</span>`,
        recordId: record.resId,
        recordModel: record.resModel,
        versionedFieldName: "body",
        historyMetadata,
        restoreRequested: (html, close) => {
            if (!record.data.user_can_write) {
                notification.add(_t("You can read this article, not change it."), { type: "warning" });
                return;
            }
            dialog.add(ConfirmationDialog, {
                title: _t("Restore this version?"),
                body: _t(
                    "The text of the article goes back to the selected version. The current text stays in the history."
                ),
                confirmLabel: _t("Restore"),
                confirm: async () => {
                    const metadata = getHtmlFieldMetadata(record.data.body);
                    await record.update({ body: setHtmlFieldMetadata(html, metadata) });
                    await record.save();
                    close();
                },
            });
        },
    });
}

export class KnowledgeToolbar extends Component {
    static template = "om_knowledge.Toolbar";
    props = useProps({ ...standardWidgetProps });

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
    }

    get record() {
        return this.props.record;
    }

    get breadcrumb() {
        return this.record.data.breadcrumb || [];
    }

    get favoriteTitle() {
        return this.record.data.is_favorite ? _t("Remove from Favorites") : _t("Add to Favorites");
    }

    get categoryInfo() {
        return CATEGORY_INFO[this.record.data.category] || CATEGORY_INFO.workspace;
    }

    openArticle(articleId) {
        this.env.omKnowledge?.openArticle(articleId);
    }

    async ensureSaved() {
        if (await this.record.isDirty()) {
            return this.record.save();
        }
        return true;
    }

    async toggleFavorite() {
        if (!(await this.ensureSaved())) {
            return;
        }
        await this.orm.call(this.record.resModel, "action_toggle_favorite", [[this.record.resId]]);
        await this.record.load();
        this.env.omKnowledge?.reloadTree();
    }

    async openShare() {
        if (!(await this.ensureSaved())) {
            return;
        }
        const action = await this.orm.call(this.record.resModel, "action_open_access", [[this.record.resId]]);
        await this.actionService.doAction(action, {
            onClose: async () => {
                await this.record.load();
                this.env.omKnowledge?.reloadTree();
            },
        });
    }

    openHistory() {
        openArticleHistory(this.env, this.record);
    }
}

registry.category("view_widgets").add("om_knowledge_toolbar", { component: KnowledgeToolbar });
