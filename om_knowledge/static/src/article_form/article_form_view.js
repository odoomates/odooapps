import { EventBus, onMounted, onWillStart, onWillUnmount } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useSubEnv } from "@web/owl2/utils";
import { formView } from "@web/views/form/form_view";
import { FormController } from "@web/views/form/form_controller";
import { FormRenderer } from "@web/views/form/form_renderer";
import { KnowledgeSidebar } from "../sidebar/sidebar";
import { openArticleHistory } from "../toolbar/toolbar";

const ARTICLE_URL = /^\/odoo\/knowledge\/(\d+)\/?$/;

export class KnowledgeArticleFormController extends FormController {
    static template = "om_knowledge.ArticleFormView";
    static components = { ...FormController.components, KnowledgeSidebar };

    setup() {
        super.setup();
        this.knowledgeBus = new EventBus();
        useSubEnv({
            omKnowledge: {
                bus: this.knowledgeBus,
                openArticle: (articleId) => this.openArticle(articleId),
                reloadTree: () => this.knowledgeBus.trigger("reload"),
                refreshArticle: () => this.refreshArticle(),
            },
        });
        this.knowledgeIsManager = false;
        onWillStart(async () => {
            this.knowledgeIsManager = await user.hasGroup("om_knowledge.group_om_knowledge_manager");
        });
        const onClickLink = (ev) => this.onClickArticleLink(ev);
        onMounted(() => {
            this.rootRef()?.addEventListener("click", onClickLink, true);
            if (this.model.root.isNew) {
                this.openHome();
            }
        });
        onWillUnmount(() => this.rootRef()?.removeEventListener("click", onClickLink, true));
    }

    get className() {
        // the comments go under the article, which keeps the full width
        const className = { ...super.className, o_om_knowledge_view: true };
        delete className["o_xxl_form_view h-100"];
        return className;
    }

    get activeArticleId() {
        return this.model.root.resId || 0;
    }

    async openHome() {
        await this.actionService.doAction("om_knowledge.action_om_knowledge_home", {
            stackPosition: "replaceCurrentAction",
        });
    }

    /**
     * Show another article in place, saving the current one first.
     *
     * @param {number} articleId
     */
    async openArticle(articleId) {
        if (!articleId || articleId === this.model.root.resId) {
            return;
        }
        if (await this.model.root.isDirty()) {
            const saved = await this.model.root.save();
            if (!saved) {
                return;
            }
        }
        await this.model.load({ resId: articleId, resIds: [articleId] });
        this.env.config.setDisplayName(this.displayName());
    }

    async refreshArticle() {
        const root = this.model.root;
        if (await root.isDirty()) {
            await root.save();
        }
        await root.load();
    }

    /**
     * Links to other articles open in place, out of the edited text.
     */
    onClickArticleLink(ev) {
        const link = ev.target.closest("a[href]");
        if (!link || ev.ctrlKey || ev.metaKey || link.isContentEditable) {
            return;
        }
        const origin = browser.location.origin;
        const url = new URL(link.href, origin);
        const match = url.origin === origin && url.pathname.match(ARTICLE_URL);
        if (match) {
            ev.preventDefault();
            ev.stopPropagation();
            this.openArticle(parseInt(match[1]));
        }
    }

    async onRecordSaved(record, changes) {
        await super.onRecordSaved(...arguments);
        if (["name", "icon", "parent_id", "active"].some((fieldName) => fieldName in changes)) {
            this.knowledgeBus.trigger("reload");
        }
    }

    async duplicateRecord() {
        await super.duplicateRecord();
        this.knowledgeBus.trigger("reload");
    }

    get archiveDialogProps() {
        return {
            ...super.archiveDialogProps,
            title: _t("Move to Trash"),
            body: _t(
                "Move this article and its sub-articles to the trash? You can restore them from the Trash menu."
            ),
            confirmLabel: _t("Move to Trash"),
            confirm: () => this.moveToTrash(),
        };
    }

    async moveToTrash() {
        const parentId = this.model.root.data.parent_id?.id;
        await this.model.root.archive();
        this.knowledgeBus.trigger("reload");
        if (parentId) {
            await this.openArticle(parentId);
        } else {
            await this.openHome();
        }
    }

    getStaticActionMenuItems() {
        const items = super.getStaticActionMenuItems();
        items.archive = {
            ...items.archive,
            description: _t("Move to Trash"),
            icon: "delete",
            isAvailable: () => this.model.root.isActive && this.model.root.data.user_can_write,
        };
        items.unarchive = {
            ...items.unarchive,
            description: _t("Restore from Trash"),
            icon: "restore_from_trash",
            isAvailable: () => !this.model.root.isActive && this.model.root.data.user_can_write,
        };
        items.duplicate = {
            ...items.duplicate,
            isAvailable: () => this.model.root.data.user_can_write,
        };
        delete items.delete;
        items.omKnowledgeHistory = {
            sequence: 15,
            icon: "history",
            description: _t("Version History"),
            callback: () => openArticleHistory(this.env, this.model.root),
        };
        items.omKnowledgeTemplate = {
            sequence: 35,
            icon: "library_add",
            description: _t("Save as Template"),
            isAvailable: () => this.knowledgeIsManager,
            callback: async () => {
                await this.model.root.save();
                const action = await this.orm.call(this.props.resModel, "action_save_as_template", [
                    [this.model.root.resId],
                ]);
                await this.actionService.doAction(action);
            },
        };
        return items;
    }
}

export class KnowledgeArticleFormRenderer extends FormRenderer {
    mailLayout() {
        const layout = super.mailLayout(...arguments);
        return layout === "SIDE_CHATTER" ? "BOTTOM_CHATTER" : layout;
    }
}

export const knowledgeArticleFormView = {
    ...formView,
    Controller: KnowledgeArticleFormController,
    Renderer: KnowledgeArticleFormRenderer,
};

registry.category("views").add("om_knowledge_article_form", knowledgeArticleFormView);
