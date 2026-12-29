import { EventBus, onMounted, onWillStart, onWillUnmount } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { browser } from "@web/core/browser/browser";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { RelationalModel } from "@web/model/relational_model/relational_model";
import { useSubEnv } from "@web/owl2/utils";
import { formView } from "@web/views/form/form_view";
import { FormController } from "@web/views/form/form_controller";
import { FormRenderer } from "@web/views/form/form_renderer";
import { KnowledgeSidebar } from "../sidebar/sidebar";
import { openArticleHistory } from "../toolbar/toolbar";

const ARTICLE_URL = /^\/odoo\/knowledge\/(\d+)\/?$/;

/**
 * An article knows which version of its text is edited, also when it is saved without connection and sent later.
 */
class KnowledgeArticleRecord extends RelationalModel.Record {
    get bodyRevision() {
        return this.editedRevision ?? (this.data.html_field_history_metadata?.body?.[0]?.revision_id || 0);
    }

    /**
     * What tells the server which version was edited. A text saved without connection makes a version of its own
     * once it is sent: the next text comes from that one.
     */
    get versionValues() {
        return { body_revision: this.bodyRevision, body_revision_or_mine: this.isSavedOffline || false };
    }

    setOfflineChanges(id) {
        const result = super.setOfflineChanges(...arguments);
        const scheduled = this.model.offlinePlugin._ormToSync()[this.offlineId];
        const revision = scheduled?.value.args[1].body_revision;
        if (revision !== undefined) {
            this.editedRevision = revision;
            this.isSavedOffline = true;
        }
        return result;
    }

    _setData(data, { keepChanges } = {}) {
        if (keepChanges && (this.isBodyEdited || "body" in (this._changes || {}))) {
            // newer values for a text that is being edited: it still comes from the version shown before
            this.editedRevision = this.bodyRevision;
        } else {
            this.editedRevision = undefined;
            this.isSavedOffline = false;
            this.isBodyEdited = false;
        }
        return super._setData(...arguments);
    }

    _offlineSave() {
        const versionValues = this.versionValues;
        const result = super._offlineSave();
        const { offlinePlugin } = this.model;
        const { model, method, args, kwargs, extras } = offlinePlugin._ormToSync()[this.offlineId].value;
        const [ids, changes] = args;
        if (ids.length && "body" in changes) {
            const versioned = { ...changes, ...versionValues };
            offlinePlugin.scheduleORM(model, method, [ids, versioned], kwargs, { id: this.offlineId, extras });
            this.editedRevision = versionValues.body_revision;
            this.isSavedOffline = true;
        }
        return result;
    }

    /**
     * The user decided about a text that was saved without connection and refused later: it is not proposed again,
     * unless changes of other fields wait with it.
     */
    forgetRefusedSave(fields) {
        const { offlinePlugin } = this.model;
        const scheduled = offlinePlugin._ormToSync()[this.offlineId];
        const isDecided = (fieldName) => fieldName.startsWith("body_revision") || fields.includes(fieldName);
        if (scheduled?.value.extras.error && Object.keys(scheduled.value.args[1]).every(isDecided)) {
            offlinePlugin.removeScheduledORM(this.offlineId);
        }
    }
}

export class KnowledgeArticleModel extends RelationalModel {
    static Record = KnowledgeArticleRecord;
}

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
                saveArticle: () => this.saveArticle(),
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
        if (!(await this.saveArticle())) {
            return;
        }
        await this.model.load({ resId: articleId, resIds: [articleId] });
        this.env.config.setDisplayName(this.displayName());
    }

    async refreshArticle() {
        if (await this.saveArticle()) {
            await this.model.root.load();
        }
    }

    /**
     * @returns {Promise<boolean>} whether the changes of the article, if any, are saved
     */
    async saveArticle() {
        return !(await this.model.root.isDirty()) || Boolean(await this.save());
    }

    // ------------------------------------------------------------------
    // two people in the same article
    // ------------------------------------------------------------------

    onWillLoadRoot() {
        super.onWillLoadRoot(...arguments);
        this.savedWithoutReload = false;
    }

    /**
     * Tell the server which version of the text was edited, so that it refuses to replace a newer one.
     */
    async onWillSaveRecord(record, changes) {
        if (record.resId && "body" in changes && !this.savedWithoutReload && !this.overwriteBody) {
            Object.assign(changes, record.versionValues);
        }
        this.savingFields = Object.keys(changes);
        return super.onWillSaveRecord(...arguments);
    }

    async onSaveError(error, { discard, retry }, leaving) {
        if (!error.data?.context?.om_knowledge_conflict) {
            return super.onSaveError(...arguments);
        }
        const record = this.model.root;
        const fields = this.savingFields;
        const choice = await new Promise((resolve) => {
            this.model.dialog.add(
                ConfirmationDialog,
                {
                    title: _t("Two versions of the text"),
                    body: error.data.message,
                    confirmLabel: _t("Save my version"),
                    confirm: () => resolve("mine"),
                    cancelLabel: _t("Take the other version"),
                    cancel: () => resolve("other"),
                    dismiss: () => resolve("stay"),
                },
                { onClose: () => resolve("stay") }
            );
        });
        if (choice === "mine") {
            this.overwriteBody = true;
            try {
                const saved = await retry();
                if (saved) {
                    record.forgetRefusedSave(fields);
                }
                return saved;
            } finally {
                this.overwriteBody = false;
            }
        }
        if (choice === "other") {
            discard();
            record.forgetRefusedSave(fields);
            if (!leaving) {
                // loaded once this save is over
                record.load();
            }
            return true;
        }
        return false;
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
        this.savedWithoutReload = true;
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
                if (!(await this.saveArticle())) {
                    return;
                }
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
    Model: KnowledgeArticleModel,
    Renderer: KnowledgeArticleFormRenderer,
};

registry.category("views").add("om_knowledge_article_form", knowledgeArticleFormView);
