import { Component, onMounted, onWillDestroy, proxy, signal, t, useOnChange, useProps } from "@odoo/owl";
import { deserializeDateTime, formatDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { debounce } from "@web/core/utils/timing";
import {
    CONTEXT_SIZE,
    findAnchor,
    getTextMap,
    offsetsFromRange,
    rangeFromOffsets,
} from "./anchor";

const HIGHLIGHT = "om-knowledge-comment";
const ACTIVE_HIGHLIGHT = "om-knowledge-comment-active";
const ARTICLE_MODEL = "om.knowledge.article";
const COMMENT_MODEL = "om.knowledge.comment";

/**
 * Comments on the text of an article: select some text to start a thread, reply, resolve. The commented text is
 * highlighted without changing the article, and found again when the text around it changes.
 */
export class KnowledgeComments extends Component {
    static template = "om_knowledge.Comments";
    props = useProps({ record: t.object() });

    buttonRef = signal.ref();

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.state = proxy({
            threads: [],
            open: false,
            showResolved: false,
            activeId: false,
            draft: null,
            floating: null,
            top: 0,
            detachedIds: [],
        });
        this.ranges = new Map();
        this.refreshHighlights = debounce(() => this.computeHighlights(), 250);
        this.onSelectionChange = debounce(() => this.updateFloatingButton(), 200);
        this.onDocumentClick = (ev) => this.onBodyClick(ev);
        this.observer = new MutationObserver(() => this.refreshHighlights());

        useOnChange(
            () => [this.props.record.resId],
            () => {
                this.state.draft = null;
                this.state.activeId = false;
                this.load();
            }
        );
        onMounted(() => {
            document.addEventListener("selectionchange", this.onSelectionChange);
            document.addEventListener("click", this.onDocumentClick, true);
            const body = this.bodyEl;
            if (body) {
                this.observer.observe(body, { subtree: true, childList: true, characterData: true });
            }
            // the comments may be there before the text
            this.refreshHighlights();
        });
        onWillDestroy(() => {
            document.removeEventListener("selectionchange", this.onSelectionChange);
            document.removeEventListener("click", this.onDocumentClick, true);
            this.observer.disconnect();
            if (window.CSS?.highlights) {
                CSS.highlights.delete(HIGHLIGHT);
                CSS.highlights.delete(ACTIVE_HIGHLIGHT);
            }
        });
    }

    // ------------------------------------------------------------------
    // Data
    // ------------------------------------------------------------------

    async load() {
        const resId = this.props.record.resId;
        if (!resId) {
            this.setThreads([]);
            return;
        }
        this.setThreads(await this.orm.call(ARTICLE_MODEL, "get_comments", [[resId]]));
    }

    setThreads(threads) {
        this.state.threads = threads;
        this.computeHighlights();
    }

    get openThreads() {
        return this.state.threads.filter((thread) => !thread.is_resolved);
    }

    get resolvedThreads() {
        return this.state.threads.filter((thread) => thread.is_resolved);
    }

    get visibleThreads() {
        return this.state.showResolved ? this.state.threads : this.openThreads;
    }

    get buttonTitle() {
        return _t("Comments on the text");
    }

    isDetached(thread) {
        return this.state.detachedIds.includes(thread.id);
    }

    formatDate(date) {
        return formatDateTime(deserializeDateTime(date));
    }

    // ------------------------------------------------------------------
    // The text of the article
    // ------------------------------------------------------------------

    get bodyEl() {
        return this.buttonRef()?.closest(".o_form_renderer")?.querySelector(".o_om_knowledge_body") || null;
    }

    get contentEl() {
        const body = this.bodyEl;
        return (
            body?.querySelector(".odoo-editor-editable") ||
            body?.querySelector(".o_readonly") ||
            body
        );
    }

    computeHighlights() {
        const content = this.contentEl;
        this.ranges.clear();
        const detachedIds = [];
        if (content) {
            const map = getTextMap(content);
            for (const thread of this.state.threads) {
                const anchor = findAnchor(map.text, thread.quote, thread.prefix, thread.suffix);
                if (!anchor) {
                    detachedIds.push(thread.id);
                    continue;
                }
                if (!thread.is_resolved) {
                    const range = rangeFromOffsets(map, anchor.start, anchor.end);
                    if (range) {
                        this.ranges.set(thread.id, range);
                    }
                }
            }
        }
        this.state.detachedIds = detachedIds;
        if (!window.CSS?.highlights || !window.Highlight) {
            return;
        }
        const ranges = [...this.ranges.entries()];
        CSS.highlights.set(
            HIGHLIGHT,
            new Highlight(...ranges.filter(([id]) => id !== this.state.activeId).map(([, r]) => r))
        );
        CSS.highlights.set(
            ACTIVE_HIGHLIGHT,
            new Highlight(...ranges.filter(([id]) => id === this.state.activeId).map(([, r]) => r))
        );
    }

    /**
     * The selected text of the article, with the text around it, or null.
     */
    getSelectedQuote() {
        const content = this.contentEl;
        const selection = document.getSelection();
        if (!content || !selection || selection.isCollapsed || !selection.rangeCount) {
            return null;
        }
        const range = selection.getRangeAt(0);
        if (!content.contains(range.commonAncestorContainer)) {
            return null;
        }
        const map = getTextMap(content);
        const offsets = offsetsFromRange(map, range);
        if (!offsets) {
            return null;
        }
        const quote = map.text.slice(offsets.start, offsets.end);
        if (!quote.trim()) {
            return null;
        }
        return {
            quote,
            prefix: map.text.slice(Math.max(offsets.start - CONTEXT_SIZE, 0), offsets.start),
            suffix: map.text.slice(offsets.end, offsets.end + CONTEXT_SIZE),
            rect: range.getBoundingClientRect(),
            contentRect: content.getBoundingClientRect(),
        };
    }

    updateFloatingButton() {
        const selected = this.props.record.resId && this.getSelectedQuote();
        if (!selected) {
            this.state.floating = null;
            return;
        }
        this.selected = selected;
        this.state.floating = {
            top: Math.max(selected.rect.top - 4, 0),
            left: Math.min(selected.contentRect.right + 8, window.innerWidth - 120),
        };
    }

    onBodyClick(ev) {
        const content = this.contentEl;
        if (!content || !content.contains(ev.target) || !this.ranges.size) {
            return;
        }
        let node;
        let offset;
        if (document.caretPositionFromPoint) {
            const position = document.caretPositionFromPoint(ev.clientX, ev.clientY);
            node = position?.offsetNode;
            offset = position?.offset;
        } else if (document.caretRangeFromPoint) {
            const range = document.caretRangeFromPoint(ev.clientX, ev.clientY);
            node = range?.startContainer;
            offset = range?.startOffset;
        }
        if (!node) {
            return;
        }
        for (const [threadId, range] of this.ranges) {
            try {
                if (range.isPointInRange(node, offset) && range.comparePoint(node, offset) === 0) {
                    this.openThread(threadId);
                    return;
                }
            } catch {
                // the node is not in the same document
            }
        }
    }

    // ------------------------------------------------------------------
    // Actions
    // ------------------------------------------------------------------

    setPanelTop() {
        const form = this.buttonRef()?.closest(".o_form_view_container, .o_form_renderer");
        this.state.top = Math.max(form?.getBoundingClientRect().top || 0, 0);
    }

    toggle() {
        this.setPanelTop();
        this.state.open = !this.state.open;
        if (!this.state.open) {
            this.state.activeId = false;
            this.computeHighlights();
        }
    }

    close() {
        this.state.open = false;
        this.state.draft = null;
        this.state.activeId = false;
        this.computeHighlights();
    }

    startComment() {
        const selected = this.selected || this.getSelectedQuote();
        if (!selected) {
            return;
        }
        this.setPanelTop();
        this.state.draft = { quote: selected.quote, prefix: selected.prefix, suffix: selected.suffix, body: "" };
        this.state.floating = null;
        this.state.open = true;
    }

    openThread(threadId) {
        this.setPanelTop();
        this.state.open = true;
        this.state.activeId = threadId;
        const thread = this.state.threads.find((t) => t.id === threadId);
        if (thread?.is_resolved) {
            this.state.showResolved = true;
        }
        this.computeHighlights();
        this.ranges.get(threadId)?.startContainer.parentElement?.scrollIntoView({
            block: "center",
            behavior: "smooth",
        });
    }

    async saveDraft() {
        const draft = this.state.draft;
        if (!draft?.body.trim()) {
            return;
        }
        if (this.props.record.data.user_can_write && !(await this.env.omKnowledge.saveArticle())) {
            return;
        }
        const threads = await this.orm.call(ARTICLE_MODEL, "add_comment", [
            [this.props.record.resId],
            draft.quote,
            draft.prefix,
            draft.suffix,
            draft.body,
        ]);
        this.state.draft = null;
        this.setThreads(threads);
        this.state.activeId = threads.at(-1)?.id || false;
        this.computeHighlights();
    }

    async reply(thread, ev) {
        const textarea = ev.target.closest(".o_om_knowledge_comment_thread").querySelector("textarea");
        const body = textarea.value.trim();
        if (!body) {
            return;
        }
        this.setThreads(await this.orm.call(COMMENT_MODEL, "reply", [[thread.id], body]));
        textarea.value = "";
    }

    async resolve(thread) {
        this.setThreads(await this.orm.call(COMMENT_MODEL, "action_resolve", [[thread.id]]));
        if (this.state.activeId === thread.id) {
            this.state.activeId = false;
        }
        this.notification.add(_t("Comment resolved."), { type: "success" });
    }

    async reopen(thread) {
        this.setThreads(await this.orm.call(COMMENT_MODEL, "action_reopen", [[thread.id]]));
    }

    async deleteThread(thread) {
        await this.orm.unlink(COMMENT_MODEL, [thread.id]);
        await this.load();
    }

    onReplyKeydown(thread, ev) {
        if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) {
            this.reply(thread, ev);
        }
    }

    onDraftKeydown(ev) {
        if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) {
            this.saveDraft();
        }
    }
}
