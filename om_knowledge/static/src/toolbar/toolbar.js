import { Component, markup } from "@odoo/owl";
import { HistoryDialog } from "@html_editor/components/history_dialog/history_dialog";
import { getHtmlFieldMetadata, setHtmlFieldMetadata } from "@html_editor/fields/html_field";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";
import { KnowledgeComments } from "../comments/comments";

const CATEGORY_INFO = {
    workspace: { icon: "fa fa-building-o", label: _t("Workspace") },
    shared: { icon: "fa fa-users", label: _t("Shared") },
    private: { icon: "fa fa-lock", label: _t("Private") },
};

/**
 * The history shows a placeholder for the embedded blocks of a version: the restored text has the blocks.
 */
class KnowledgeHistoryDialog extends HistoryDialog {
    async _onRestoreRevisionClick() {
        const { recordId, recordModel, versionedFieldName, restoreRequested, close } = this.props;
        const revisionId = this.state.revisionId;
        if (revisionId === -1) {
            // the current text
            close();
            return;
        }
        const content = await this.orm.call(recordModel, "html_field_history_get_content_at_revision", [
            recordId,
            versionedFieldName,
            revisionId,
        ]);
        restoreRequested(content, close);
    }
}

/**
 * Open the version history of the body of the article, to compare and restore an older version.
 *
 * @param {Object} env
 * @param {import("@web/model/relational_model/record").Record} record
 */
export async function openArticleHistory(env, record) {
    const { dialog, notification } = env.services;
    if (!(await env.omKnowledge.saveArticle())) {
        return;
    }
    const historyMetadata = record.data.html_field_history_metadata?.body;
    if (!historyMetadata?.length) {
        notification.add(_t("This article has no older version yet."));
        return;
    }
    dialog.add(KnowledgeHistoryDialog, {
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
                    await env.omKnowledge.saveArticle();
                    close();
                },
            });
        },
    });
}

export class KnowledgeToolbar extends Component {
    static template = "om_knowledge.Toolbar";
    static components = { KnowledgeComments };
    static props = { ...standardWidgetProps };

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
    }

    get record() {
        return this.props.record;
    }

    get linkedRecords() {
        return this.record.data.linked_records || [];
    }

    async openRecord(link) {
        await this.actionService.doAction({
            type: "ir.actions.act_window",
            res_model: link.res_model,
            res_id: link.res_id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    async unlinkRecord(link) {
        if (!(await this.ensureSaved())) {
            return;
        }
        await this.orm.unlink("om.knowledge.article.link", [link.link_id]);
        await this.record.load();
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

    ensureSaved() {
        return this.env.omKnowledge.saveArticle();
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
