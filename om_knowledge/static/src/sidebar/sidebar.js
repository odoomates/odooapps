import { Component, markRaw, onWillStart, onWillUpdateProps, proxy, t, useProps } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { useBus, useService } from "@web/core/utils/hooks";
import { useDebounced } from "@web/core/utils/timing";
import { KnowledgeTemplateDialog } from "../template_dialog/template_dialog";

const MODEL = "om.knowledge.article";
const EXPANDED_KEY = "om_knowledge.expanded_article_ids";

export const SECTIONS = [
    {
        id: "workspace",
        name: _t("Workspace"),
        icon: "apartment",
        canCreate: true,
        empty: _t("No article for everyone yet."),
        moveHelp: _t("Everyone in the company will be able to edit it."),
    },
    {
        id: "shared",
        name: _t("Shared"),
        icon: "group",
        canCreate: false,
        empty: "",
        moveHelp: _t("Only the people who reach it now will keep reaching it."),
    },
    {
        id: "private",
        name: _t("Private"),
        icon: "lock",
        canCreate: true,
        empty: _t("Your private notes go here."),
        moveHelp: _t("Only you will see it: the other people lose their access."),
    },
];

/**
 * @param {Object[]} articles the articles of the tree, in their order
 */
function buildIndex(articles) {
    const byId = new Map(articles.map((article) => [article.id, article]));
    const children = new Map();
    const roots = Object.fromEntries(SECTIONS.map((section) => [section.id, []]));
    for (const article of articles) {
        if (article.parent_id && byId.has(article.parent_id)) {
            if (!children.has(article.parent_id)) {
                children.set(article.parent_id, []);
            }
            children.get(article.parent_id).push(article);
        } else {
            roots[article.category]?.push(article);
        }
    }
    return { byId, children, roots };
}

export class KnowledgeTreeNode extends Component {
    static template = "om_knowledge.TreeNode";
    props = useProps({
        node: t.object(),
        sidebar: t.object(),
        section: t.string(),
        depth: t.number(),
    });
}
KnowledgeTreeNode.components = { KnowledgeTreeNode };

export class KnowledgeSidebar extends Component {
    static template = "om_knowledge.Sidebar";
    static components = { KnowledgeTreeNode };
    props = useProps({
        activeId: t.number().optional(0),
    });

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.dialog = useService("dialog");
        this.sections = SECTIONS;
        this.state = proxy({
            index: markRaw(buildIndex([])),
            favoriteIds: [],
            expanded: this.loadExpanded(),
            drop: null,
            searchTerm: "",
            results: [],
            loaded: false,
        });
        this.dragId = null;
        this.debouncedSearch = useDebounced(() => this.runSearch(), 250);
        useBus(this.env.omKnowledge.bus, "reload", () => this.load());
        onWillStart(() => this.load());
        onWillUpdateProps((nextProps) => {
            if (nextProps.activeId !== this.props.activeId) {
                this.expandAncestors(nextProps.activeId);
            }
        });
    }

    // ------------------------------------------------------------------
    // data
    // ------------------------------------------------------------------

    async load() {
        const data = await this.orm.call(MODEL, "get_tree", []);
        this.state.index = markRaw(buildIndex(data.articles));
        this.state.favoriteIds = data.favorite_ids;
        this.state.loaded = true;
        this.expandAncestors(this.props.activeId);
    }

    loadExpanded() {
        try {
            return JSON.parse(browser.localStorage.getItem(EXPANDED_KEY) || "{}");
        } catch {
            return {};
        }
    }

    saveExpanded() {
        browser.localStorage.setItem(EXPANDED_KEY, JSON.stringify(this.state.expanded));
    }

    get favorites() {
        const { byId } = this.state.index;
        return this.state.favoriteIds.map((id) => byId.get(id)).filter(Boolean);
    }

    rootsOf(sectionId) {
        return this.state.index.roots[sectionId] || [];
    }

    childrenOf(articleId) {
        return this.state.index.children.get(articleId) || [];
    }

    hasChildren(articleId) {
        return this.state.index.children.has(articleId);
    }

    isExpanded(articleId) {
        return Boolean(this.state.expanded[articleId]);
    }

    /**
     * @returns {number[]} the ids of the shown ancestors of the article, the closest first
     */
    ancestorIds(articleId) {
        const { byId } = this.state.index;
        const ids = [];
        let article = byId.get(articleId);
        while (article && article.parent_id && byId.has(article.parent_id)) {
            ids.push(article.parent_id);
            article = byId.get(article.parent_id);
        }
        return ids;
    }

    sectionOf(articleId) {
        const { byId } = this.state.index;
        const ancestors = this.ancestorIds(articleId);
        const root = byId.get(ancestors.length ? ancestors[ancestors.length - 1] : articleId);
        return root?.category;
    }

    expandAncestors(articleId) {
        const ids = this.ancestorIds(articleId).filter((id) => !this.state.expanded[id]);
        if (ids.length) {
            for (const id of ids) {
                this.state.expanded[id] = true;
            }
            this.saveExpanded();
        }
    }

    // ------------------------------------------------------------------
    // actions
    // ------------------------------------------------------------------

    open(articleId) {
        this.env.omKnowledge.openArticle(articleId);
    }

    toggle(articleId) {
        this.state.expanded[articleId] = !this.state.expanded[articleId];
        this.saveExpanded();
    }

    async createArticle(sectionId, parentId = false) {
        const articleId = await this.orm.call(MODEL, "create_article", [sectionId, parentId]);
        if (parentId) {
            this.state.expanded[parentId] = true;
            this.saveExpanded();
        }
        await this.load();
        await this.env.omKnowledge.openArticle(articleId);
    }

    openTemplates() {
        this.dialog.add(KnowledgeTemplateDialog, {
            onSelect: async (templateId, sectionId) => {
                const articleId = await this.orm.call(MODEL, "create_article", [
                    sectionId,
                    false,
                    templateId,
                ]);
                await this.load();
                await this.env.omKnowledge.openArticle(articleId);
            },
        });
    }

    openTrash() {
        this.actionService.doAction("om_knowledge.action_om_knowledge_article_trash");
    }

    // ------------------------------------------------------------------
    // search
    // ------------------------------------------------------------------

    onSearchInput(ev) {
        this.state.searchTerm = ev.target.value;
        this.debouncedSearch();
    }

    onSearchKeydown(ev) {
        if (ev.key === "Escape") {
            this.clearSearch();
        } else if (ev.key === "Enter" && this.state.results.length) {
            this.openResult(this.state.results[0].id);
        }
    }

    clearSearch() {
        this.state.searchTerm = "";
        this.state.results = [];
    }

    async runSearch() {
        const term = this.state.searchTerm.trim();
        const results = term ? await this.orm.call(MODEL, "search_articles", [term]) : [];
        if (term === this.state.searchTerm.trim()) {
            this.state.results = results;
        }
    }

    openResult(articleId) {
        this.clearSearch();
        this.open(articleId);
    }

    // ------------------------------------------------------------------
    // drag and drop
    // ------------------------------------------------------------------

    isDrop(id, position) {
        const drop = this.state.drop;
        return Boolean(drop && drop.id === id && drop.position === position);
    }

    isDescendant(articleId, ancestorId) {
        return this.ancestorIds(articleId).includes(ancestorId);
    }

    canDropOn(node) {
        return Boolean(
            this.dragId && this.dragId !== node.id && !this.isDescendant(node.id, this.dragId)
        );
    }

    onDragStart(ev, node) {
        if (!node.can_write) {
            ev.preventDefault();
            return;
        }
        ev.stopPropagation();
        this.dragId = node.id;
        ev.dataTransfer.effectAllowed = "move";
        ev.dataTransfer.setData("text/plain", String(node.id));
    }

    onDragOver(ev, node) {
        if (!this.canDropOn(node)) {
            return;
        }
        ev.preventDefault();
        ev.stopPropagation();
        ev.dataTransfer.dropEffect = "move";
        const rect = ev.currentTarget.getBoundingClientRect();
        const y = ev.clientY - rect.top;
        let position = "inside";
        if (y < rect.height * 0.25) {
            position = "before";
        } else if (y > rect.height * 0.75) {
            position = "after";
        }
        if (position === "inside" && !node.can_write) {
            position = y < rect.height / 2 ? "before" : "after";
        }
        if (!this.isDrop(node.id, position)) {
            this.state.drop = { id: node.id, position };
        }
    }

    onDragLeave(ev, id) {
        if (!ev.currentTarget.contains(ev.relatedTarget) && this.state.drop?.id === id) {
            this.state.drop = null;
        }
    }

    onDragEnd() {
        this.dragId = null;
        this.state.drop = null;
    }

    async onDrop(ev, node, sectionId) {
        ev.preventDefault();
        ev.stopPropagation();
        const drop = this.state.drop;
        const dragId = this.dragId;
        this.onDragEnd();
        if (!drop || drop.id !== node.id || !dragId) {
            return;
        }
        let parentId = false;
        let beforeId = false;
        if (drop.position === "inside") {
            parentId = node.id;
        } else {
            const { byId } = this.state.index;
            parentId = node.parent_id && byId.has(node.parent_id) ? node.parent_id : false;
            if (drop.position === "before") {
                beforeId = node.id;
            } else {
                const siblings = parentId ? this.childrenOf(parentId) : this.rootsOf(sectionId);
                const index = siblings.indexOf(node);
                beforeId = siblings.slice(index + 1).find((sibling) => sibling.id !== dragId)?.id || false;
            }
        }
        await this.move(dragId, parentId, beforeId, sectionId);
    }

    onDragOverSection(ev, sectionId) {
        if (!this.dragId) {
            return;
        }
        ev.preventDefault();
        ev.dataTransfer.dropEffect = "move";
        if (!this.isDrop(sectionId, "section")) {
            this.state.drop = { id: sectionId, position: "section" };
        }
    }

    async onDropSection(ev, sectionId) {
        ev.preventDefault();
        const dragId = this.dragId;
        this.onDragEnd();
        if (dragId) {
            await this.move(dragId, false, false, sectionId);
        }
    }

    async confirmMove(sectionId) {
        const section = SECTIONS.find((s) => s.id === sectionId);
        return new Promise((resolve) => {
            this.dialog.add(
                ConfirmationDialog,
                {
                    title: _t("Move to %s", section.name),
                    body: section.moveHelp,
                    confirmLabel: _t("Move"),
                    confirm: () => resolve(true),
                    cancel: () => resolve(false),
                },
                { onClose: () => resolve(false) }
            );
        });
    }

    async move(articleId, parentId, beforeId, sectionId) {
        if (parentId) {
            sectionId = this.sectionOf(parentId);
        }
        if (this.sectionOf(articleId) !== sectionId && !(await this.confirmMove(sectionId))) {
            return;
        }
        await this.orm.call(MODEL, "move_to", [[articleId], parentId, beforeId, sectionId]);
        if (parentId) {
            this.state.expanded[parentId] = true;
            this.saveExpanded();
        }
        await this.load();
        if (articleId === this.props.activeId) {
            await this.env.omKnowledge.refreshArticle();
        }
    }
}
