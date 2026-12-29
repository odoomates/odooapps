import { Component, useEffect, useState } from "@odoo/owl";
import { Chatter } from "@mail/chatter/web_portal/chatter";
import { Dropdown } from "@web/core/dropdown/dropdown";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { SelectCreateDialog } from "@web/views/view_dialogs/select_create_dialog";

const ARTICLE_MODEL = "om.knowledge.article";

/**
 * The articles of a record, in the top bar of its chatter: open them, write a new one about the record, or link
 * an existing one.
 */
export class KnowledgeRecordArticles extends Component {
    static template = "om_knowledge.RecordArticles";
    static components = { Dropdown, DropdownItem };
    static props = { resModel: String, resId: true };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.state = useState({ articles: [], loaded: false });
        useEffect(
            (resModel, resId) => {
                this.load(resModel, resId);
            },
            () => [this.props.resModel, this.props.resId]
        );
    }

    get title() {
        return _t("Knowledge articles of this record");
    }

    async load(resModel = this.props.resModel, resId = this.props.resId) {
        if (!resId) {
            this.state.articles = [];
            return;
        }
        try {
            const result = await this.orm.call(ARTICLE_MODEL, "get_record_articles", [resModel, resId]);
            this.state.articles = result.articles;
        } catch {
            this.state.articles = [];
        }
        this.state.loaded = true;
    }

    async openArticle(articleId) {
        const action = await this.orm.call(ARTICLE_MODEL, "action_open_article", [[articleId]]);
        await this.action.doAction(action);
    }

    async createArticle() {
        const articleId = await this.orm.call(ARTICLE_MODEL, "create_article_for_record", [
            this.props.resModel,
            this.props.resId,
        ]);
        await this.openArticle(articleId);
    }

    linkArticle() {
        const linked = this.state.articles.map((article) => article.id);
        this.dialog.add(SelectCreateDialog, {
            title: _t("Link Articles"),
            resModel: ARTICLE_MODEL,
            domain: [["id", "not in", linked]],
            noCreate: true,
            multiSelect: true,
            onSelected: async (articleIds) => {
                await this.orm.call(ARTICLE_MODEL, "link_record", [
                    articleIds,
                    this.props.resModel,
                    this.props.resId,
                ]);
                await this.load();
            },
        });
    }

    async unlink(article) {
        await this.orm.unlink("om.knowledge.article.link", [article.link_id]);
        await this.load();
    }
}

Object.assign(Chatter.components, { KnowledgeRecordArticles });
