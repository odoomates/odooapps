import {
    Component,
    markup,
    onMounted,
    onPatched,
    onWillDestroy,
    onWillUnmount,
    proxy,
    signal,
    t,
    untrack,
    useEffect,
    usePlugin,
} from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { useCommand } from "@web/core/commands/command_hook";
import { deserializeDateTime, formatDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { session } from "@web/session";

import { AiAssistantPlugin } from "./assistant_plugin";
import { ChangeCard } from "./change_card";

const HOTKEY = "alt+shift+j";
const POLL_EVERY = 5000;
const LAST_KEY = `om_ai_assistant.last.${session.db}.${user.userId}`;
const WAITING = ["pending", "running"];

/**
 * The assistant beside the page. It sits next to the web client, not inside it: the
 * page only gets narrower (see assistant_panel.scss), whatever view or theme it has.
 */
export class AiAssistantPanel extends Component {
    static template = "om_ai_assistant.Panel";
    static components = { ChangeCard };

    assistant = usePlugin(AiAssistantPlugin);
    question = signal("", { type: t.string() });
    inputRef = signal.ref(HTMLTextAreaElement);
    listRef = signal.ref(HTMLDivElement);

    setup() {
        this.action = useService("action");
        this.busService = useService("bus_service");
        this.notification = useService("notification");
        this.orm = useService("orm");
        this.ui = useService("ui");
        this.state = proxy({
            problem: false,
            conversations: [],
            conversation: null,
            showHistory: false,
            renaming: false,
            // the screen is shared until the user removes it from the question
            shared: true,
            info: null,
            unsaved: false,
            sending: false,
            error: "",
            // text of the answer being written: {id, step, text}
            live: null,
        });
        this.ready = null;
        this.infoCall = 0;
        this.scrollDown = false;

        useCommand(_t("AI Assistant"), () => this.toggle(), {
            category: "default",
            hotkey: HOTKEY,
            global: true,
            hotkeyOptions: { bypassEditableProtection: true },
        });

        const subscriptions = [
            this.busService.subscribe("om_ai_assistant/text", (data) => this.onLiveText(data)),
            this.busService.subscribe("om_ai_assistant/answer", (data) => this.onAnswer(data)),
        ];
        onWillDestroy(() => subscriptions.forEach((unsubscribe) => unsubscribe()));

        useEffect(() => {
            const open = this.assistant.isOpen();
            document.body.classList.toggle("o_om_ai_open", open);
            // lists measure their columns on a resize of the window
            browser.setTimeout(() => window.dispatchEvent(new Event("resize")));
            if (open) {
                untrack(() => this.start());
            }
        });
        // ask the server what the chip says each time the screen changes
        let timer;
        useEffect(() => {
            const key = this.screenKey;
            browser.clearTimeout(timer);
            if (this.assistant.isOpen()) {
                timer = browser.setTimeout(() => this.describeScreen(key), 200);
            }
        });
        const poll = browser.setInterval(() => this.poll(), POLL_EVERY);
        onWillDestroy(() => {
            browser.clearTimeout(timer);
            browser.clearInterval(poll);
        });
        onWillUnmount(() => document.body.classList.remove("o_om_ai_open"));
        onMounted(() => this.scroll());
        onPatched(() => this.scroll());
    }

    // ------------------------------------------------------------------
    // state
    // ------------------------------------------------------------------

    get view() {
        return this.assistant.view();
    }

    get screenKey() {
        const view = this.view;
        const data = view?.data;
        return data ? JSON.stringify([data, view.type === "form" ? view.root.data.display_name : false]) : "";
    }

    get messages() {
        return this.state.conversation?.messages || [];
    }

    get waiting() {
        return this.messages.find((message) => WAITING.includes(message.state));
    }

    get canShare() {
        return this.state.shared && Boolean(this.state.info?.allowed);
    }

    get chipText() {
        const { type, model_label, name } = this.state.info;
        return type === "form" ? `${model_label} ${name}` : `${model_label}: ${name}`;
    }

    get shortcuts() {
        return this.canShare && !this.waiting ? this.state.info.shortcuts : [];
    }

    get mustSave() {
        const view = this.view;
        return Boolean(this.state.shared && view && (view.isNew || view.isDirty));
    }

    get placeholder() {
        return this.canShare
            ? _t("Ask about this screen, or ask to change something")
            : _t("Ask anything about your data in Odoo");
    }

    date(value) {
        return formatDateTime(deserializeDateTime(value));
    }

    html(message) {
        // escaped and built on the server, see _render of the message
        return markup(message.html);
    }

    liveText(message) {
        // plain text, without the marks that become bold text and links at the end
        const text = this.state.live?.id === message.id ? this.state.live.text : "";
        return text.replace(/\[([^\]\n]*)\]\([^)\n]*\)?/g, "$1").replace(/\*\*|^#+ /gm, "");
    }

    // ------------------------------------------------------------------
    // server
    // ------------------------------------------------------------------

    /** Call the server; a problem is shown in the panel instead of a dialog. */
    async call(model, method, args = [], kwargs = {}) {
        this.state.error = "";
        try {
            return await this.orm.silent.call(model, method, args, kwargs);
        } catch (error) {
            this.state.error = error.data?.message || _t("Odoo cannot be reached. Please try again.");
            return null;
        }
    }

    async start() {
        const state = await this.call("om.ai.conversation", "panel_state");
        if (!state) {
            return;
        }
        Object.assign(this.state, state);
        const last = Number(browser.localStorage.getItem(LAST_KEY));
        if (!this.state.conversation && state.conversations.some(({ id }) => id === last)) {
            await this.openConversation(last);
        } else if (this.state.conversation) {
            await this.openConversation(this.state.conversation.id);
        }
    }

    async describeScreen(key) {
        const call = ++this.infoCall;
        const data = this.view?.data;
        if (!key || !data) {
            this.state.info = null;
            return;
        }
        let info = null;
        try {
            info = await this.orm.silent.call("om.ai.conversation", "describe_screen", [data]);
        } catch {
            // the chip stays empty: the question can be asked without the screen
        }
        if (call === this.infoCall) {
            this.state.info = info;
        }
    }

    setConversation(conversation) {
        this.state.conversation = conversation;
        this.state.live = null;
        this.scrollDown = true;
        if (conversation) {
            browser.localStorage.setItem(LAST_KEY, String(conversation.id));
        } else {
            browser.localStorage.removeItem(LAST_KEY);
        }
    }

    replaceMessage(data) {
        const messages = this.state.conversation?.messages;
        const index = messages ? messages.findIndex(({ id }) => id === data.id) : -1;
        if (index >= 0) {
            messages[index] = data;
            this.scrollDown = true;
        }
    }

    // ------------------------------------------------------------------
    // asking
    // ------------------------------------------------------------------

    onInputKeydown(ev) {
        if (ev.key === "Enter" && !ev.shiftKey && !ev.isComposing) {
            ev.preventDefault();
            this.send();
        }
    }

    async send(shortcut = null) {
        const text = shortcut ? "" : this.question().trim();
        if (this.state.sending || this.waiting || (!text && !shortcut)) {
            return;
        }
        const view = this.view;
        if (this.state.shared && view && (await view.hasUnsavedValues())) {
            this.state.error = _t("Save first, or remove the record from the question: the AI only sees saved values.");
            return;
        }
        let screen = null;
        if (this.canShare && view?.data) {
            screen = { ...view.data, fields: view.fields };
        }
        this.state.sending = true;
        const conversation = await this.call("om.ai.conversation", "ask", [text], {
            screen,
            shortcut,
            conversation_id: this.state.conversation?.id || null,
        });
        this.state.sending = false;
        if (conversation) {
            this.question.set("");
            this.state.showHistory = false;
            this.setConversation(conversation);
        }
    }

    async stop() {
        const message = this.waiting;
        if (message) {
            const text = this.liveText(message);
            const data = await this.call("om.ai.conversation.message", "stop", [[message.id]]);
            if (data) {
                this.replaceMessage({ ...data, html: data.html || "", stoppedText: data.html ? "" : text });
            }
        }
    }

    async poll() {
        const message = this.waiting;
        if (message && this.assistant.isOpen()) {
            try {
                const data = await this.orm.silent.call("om.ai.conversation.message", "poll", [[message.id]]);
                if (data.state !== message.state || data.paused !== message.paused) {
                    this.replaceMessage(data);
                }
            } catch {
                // the next poll or the notification tells
            }
        }
    }

    onLiveText({ id, step, offset, text }) {
        const live = this.state.live;
        if (this.waiting?.id !== id) {
            return;
        }
        if (offset === 0) {
            this.state.live = { id, step, text };
        } else if (live?.id === id && live.step === step && live.text.length === offset) {
            live.text += text;
        }
        this.scrollDown = true;
    }

    async onAnswer({ id, conversation_id }) {
        if (!this.assistant.isOpen()) {
            this.assistant.hasNews.set(true);
        }
        if (this.state.conversation?.id === conversation_id) {
            const data = await this.call("om.ai.conversation.message", "poll", [[id]]);
            if (data) {
                this.state.live = null;
                this.replaceMessage(data);
            }
        }
    }

    // ------------------------------------------------------------------
    // the screen
    // ------------------------------------------------------------------

    share(shared) {
        this.state.shared = shared;
        this.state.error = "";
    }

    async saveRecord() {
        this.state.error = "";
        await this.view.save();
    }

    // ------------------------------------------------------------------
    // answers
    // ------------------------------------------------------------------

    onAnswerClick(ev) {
        const link = ev.target.closest("a.o_om_ai_record");
        if (link) {
            ev.preventDefault();
            this.openRecord(link.dataset.model, Number(link.dataset.id));
        }
    }

    openRecord(model, id) {
        if (this.ui.isSmall) {
            this.toggle(false);
        }
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            res_id: id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    async copy(message) {
        await browser.navigator.clipboard.writeText(message.text);
        this.notification.add(_t("Copied"), { type: "success" });
    }

    /** Open the message window of Odoo with the draft: the user reads, completes and sends it. */
    async useReply(message) {
        const { model, res_id } = message.reply;
        const recipients = await rpc("/mail/thread/recipients/get_suggested_recipients", {
            thread_model: model,
            thread_id: res_id,
        });
        const ids = (type) =>
            recipients
                .filter(({ partner_id, recipient_type }) => partner_id && (recipient_type === "cc") === (type === "cc"))
                .map(({ partner_id }) => partner_id);
        const lines = message.text.split("\n").reduce((body, line, index) => {
            return index ? markup`${body}<br>${line}` : markup`${line}`;
        }, "");
        await this.action.doAction(
            {
                type: "ir.actions.act_window",
                name: _t("Compose Email"),
                res_model: "mail.compose.message",
                views: [[false, "form"]],
                target: "new",
                context: {
                    default_body: markup`<div>${lines}</div>`,
                    default_composition_mode: "comment",
                    default_model: model,
                    default_res_ids: [res_id],
                    default_partner_ids: ids("to"),
                    default_partner_cc_ids: ids("cc"),
                    default_subtype_xmlid: "mail.mt_comment",
                },
            },
            { onClose: () => this.env.bus.trigger("MAIL:RELOAD-THREAD", { model, id: res_id }) }
        );
    }

    // ------------------------------------------------------------------
    // changes
    // ------------------------------------------------------------------

    async decide(message, change, choice) {
        const ids = change.rows.map(({ id }) => id).filter(Boolean);
        const view = this.view;
        const onScreen = view?.type === "form" && ids.length && view.shows({ model: change.model, ids });
        if (choice !== "discard" && onScreen && (await view.hasUnsavedValues())) {
            return _t("Save or discard your own changes on this record first.");
        }
        const result = await this.call("om.ai.proposal", choice, [[change.id]]);
        if (!result) {
            return "";
        }
        const index = message.proposals.findIndex(({ id }) => id === change.id);
        message.proposals[index] = result.proposal;
        if (result.touched) {
            await this.refresh(result.touched);
        }
        return result.notice;
    }

    /** Show the change in the page behind the panel. */
    async refresh({ model, ids, gone }) {
        const view = this.view;
        if (!view?.shows({ model, ids })) {
            return;
        }
        if (gone && view.type === "form") {
            await this.action.restore();
            return;
        }
        await view.reload();
        for (const id of ids) {
            this.env.bus.trigger("MAIL:RELOAD-THREAD", { model, id });
        }
    }

    // ------------------------------------------------------------------
    // conversations
    // ------------------------------------------------------------------

    toggle(open) {
        this.assistant.toggle(open);
        if (this.assistant.isOpen()) {
            this.focus();
        }
    }

    newConversation() {
        this.setConversation(null);
        Object.assign(this.state, { showHistory: false, renaming: false, error: "" });
        this.focus();
    }

    async toggleHistory() {
        this.state.showHistory = !this.state.showHistory;
        this.state.renaming = false;
        if (this.state.showHistory) {
            const state = await this.call("om.ai.conversation", "panel_state");
            Object.assign(this.state, state || {});
        }
    }

    async openConversation(id) {
        const conversation = await this.call("om.ai.conversation", "open_conversation", [[id]]);
        if (conversation) {
            this.state.showHistory = false;
            this.setConversation(conversation);
        }
    }

    async rename(ev, conversation) {
        const name = ev.target.value.trim();
        this.state.renaming = false;
        if (name && name !== conversation.name) {
            const conversations = await this.call("om.ai.conversation", "rename", [[conversation.id], name]);
            this.state.conversations = conversations || this.state.conversations;
        }
    }

    onRenameKeydown(ev) {
        if (ev.key === "Enter") {
            ev.target.blur();
        } else if (ev.key === "Escape") {
            ev.stopPropagation();
            this.state.renaming = false;
        }
    }

    async remove(conversation) {
        const conversations = await this.call("om.ai.conversation", "remove", [[conversation.id]]);
        if (conversations) {
            this.state.conversations = conversations;
            if (this.state.conversation?.id === conversation.id) {
                this.setConversation(null);
            }
        }
    }

    // ------------------------------------------------------------------
    // DOM
    // ------------------------------------------------------------------

    focus() {
        if (!this.ui.isSmall) {
            browser.setTimeout(() => this.inputRef()?.focus());
        }
    }

    scroll() {
        const el = this.listRef();
        if (el && this.scrollDown) {
            this.scrollDown = false;
            el.scrollTop = el.scrollHeight;
        }
    }
}

if (session.om_ai_assistant) {
    registry.category("main_components").add("om_ai_assistant.Panel", { Component: AiAssistantPanel });
}
