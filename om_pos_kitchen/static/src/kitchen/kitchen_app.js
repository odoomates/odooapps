import { Component, onMounted, onWillStart, onWillUnmount, proxy, usePlugin, useProps } from "@odoo/owl";
import { BusPlugin } from "@bus/services/bus_plugin";
import { browser } from "@web/core/browser/browser";
import { deserializeDateTime, formatDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { ConnectionLostError } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { playSound, soundsLocked, unlockSounds } from "./sounds";

const MODEL = "om.pos.kitchen.screen";
const SCREEN_KEY = "om_pos_kitchen.screen";
const MUTE_KEY = "om_pos_kitchen.muted";
const SUMMARY_KEY = "om_pos_kitchen.summary";
// the bus says what changed; reading everything again now and then covers a message that was lost
const POLL_DELAY = 45000;
const POLL_DELAY_WITHOUT_BUS = 8000;
const RETRY_DELAY = 5000;
const HISTORY_LIMIT = 20;

/**
 * The kitchen screen: choose a screen once, then its cards. The server holds the truth: a tap sends what the
 * cook saw and what he wants, and every tablet reads the cards that changed.
 */
export class KitchenApp extends Component {
    static template = "om_pos_kitchen.App";

    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.bus = usePlugin(BusPlugin);
        this.state = proxy({
            view: "home",
            screens: [],
            screen: null,
            tickets: [],
            oldTickets: 0,
            recent: null,
            stageId: false,
            categoryId: false,
            summary: browser.localStorage.getItem(SUMMARY_KEY) === "1",
            muted: browser.localStorage.getItem(MUTE_KEY) === "1",
            soundsLocked: true,
            offlineSince: null,
            banner: null,
            failures: [],
            pending: {},
            history: [],
            now: Date.now(),
        });
        this.clockOffset = 0;
        this.queue = Promise.resolve();
        this.onBusMessage = (payload) => this.onRemoteChange(payload);
        this.onConnectionLost = () => this.goOffline();
        this.onConnectionBack = () => {
            this.busLost = false;
            this.reload();
        };
        this.onBusLost = () => {
            if (!this.busLost) {
                this.busLost = true;
                this.reload();
            }
        };
        this.onTouch = () => {
            unlockSounds();
            // the browser needs a moment to start the sound
            browser.setTimeout(() => (this.state.soundsLocked = soundsLocked()), 300);
        };
        this.onVisible = () => {
            if (document.visibilityState === "visible") {
                this.keepAwake();
                this.reload();
            }
        };
        onWillStart(() => this.restoreScreen());
        onMounted(() => {
            this.bus.subscribe("om_pos_kitchen", this.onBusMessage);
            for (const type of ["BUS:CONNECT", "BUS:RECONNECT"]) {
                this.bus.addEventListener(type, this.onConnectionBack);
            }
            this.bus.addEventListener("BUS:DISCONNECT", this.onBusLost);
            browser.addEventListener("offline", this.onConnectionLost);
            browser.addEventListener("online", this.onConnectionBack);
            browser.addEventListener("pointerdown", this.onTouch);
            document.addEventListener("visibilitychange", this.onVisible);
            this.clock = browser.setInterval(() => (this.state.now = Date.now()), 1000);
            this.poll = browser.setInterval(() => this.onPoll(), POLL_DELAY_WITHOUT_BUS);
            this.keepAwake();
        });
        onWillUnmount(() => {
            this.leaveChannel();
            this.bus.unsubscribe("om_pos_kitchen", this.onBusMessage);
            for (const type of ["BUS:CONNECT", "BUS:RECONNECT"]) {
                this.bus.removeEventListener(type, this.onConnectionBack);
            }
            this.bus.removeEventListener("BUS:DISCONNECT", this.onBusLost);
            browser.removeEventListener("offline", this.onConnectionLost);
            browser.removeEventListener("online", this.onConnectionBack);
            browser.removeEventListener("pointerdown", this.onTouch);
            document.removeEventListener("visibilitychange", this.onVisible);
            browser.clearInterval(this.clock);
            browser.clearInterval(this.poll);
            browser.clearTimeout(this.retry);
            browser.clearTimeout(this.bannerTimer);
            this.wakeLock?.release().catch(() => {});
        });
    }

    /** The tablet stays on while the screen is open, where the browser allows it. */
    async keepAwake() {
        try {
            this.wakeLock = await browser.navigator.wakeLock?.request("screen");
        } catch {
            // refused, for example on battery: the settings of the tablet decide
        }
    }

    // ------------------------------------------------------------------
    // Server
    // ------------------------------------------------------------------

    /** One call after the other, so that an old answer never replaces a newer one. */
    enqueue(callback) {
        const result = this.queue.then(callback);
        this.queue = result.catch(() => {});
        return result;
    }

    call(method, args = []) {
        return this.orm.silent.call(MODEL, method, args);
    }

    onPoll() {
        if (this.busLost || Date.now() - (this.lastRead || 0) >= POLL_DELAY) {
            this.reload();
        }
    }

    /** Read the whole screen again. Several requests waiting are only one. */
    reload() {
        if (this.state.view !== "board" || this.reloading) {
            return this.reloading;
        }
        this.reloading = this.enqueue(async () => {
            this.reloading = null;
            try {
                this.setBoard(await this.call("get_board", [this.state.screen.id]));
            } catch (error) {
                this.onError(error);
            }
        });
        return this.reloading;
    }

    onError(error) {
        if (error instanceof ConnectionLostError) {
            this.goOffline();
        } else {
            this.showBanner("danger", error?.data?.message || error?.message || String(error));
        }
    }

    goOffline() {
        this.state.offlineSince ??= Date.now();
        browser.clearTimeout(this.retry);
        this.retry = browser.setTimeout(() => this.reload(), RETRY_DELAY);
    }

    /** The server answered: say it when the screen was offline, the cook may have missed something. */
    goOnline() {
        if (!this.state.offlineSince) {
            return;
        }
        const minutes = Math.max(1, Math.round((Date.now() - this.state.offlineSince) / 60000));
        this.state.offlineSince = null;
        browser.clearTimeout(this.retry);
        this.showBanner("success", _t("Back online after %s min without connection. All orders were read again.", minutes));
    }

    get offlineTime() {
        return luxon.DateTime.fromMillis(this.state.offlineSince).toLocaleString(luxon.DateTime.TIME_SIMPLE);
    }

    showBanner(type, message) {
        this.state.banner = { type, message };
        browser.clearTimeout(this.bannerTimer);
        this.bannerTimer = browser.setTimeout(() => (this.state.banner = null), 12000);
    }

    onRemoteChange(payload) {
        if (this.state.view !== "board" || payload.screen_id !== this.state.screen.id) {
            return;
        }
        this.state.failures.push(...payload.messages);
        if (!payload.ticket_ids.length) {
            return;
        }
        this.enqueue(async () => {
            try {
                this.mergeTickets(await this.call("get_tickets", [this.state.screen.id, payload.ticket_ids]));
            } catch (error) {
                this.onError(error);
            }
        });
    }

    // ------------------------------------------------------------------
    // Choose a screen
    // ------------------------------------------------------------------

    async restoreScreen() {
        const asked = this.props.action.context?.om_pos_kitchen_screen_id;
        const stored = Number(browser.localStorage.getItem(SCREEN_KEY));
        this.state.screens = await this.call("get_screens");
        const ids = this.state.screens.map((screen) => screen.id);
        const screenId = [asked, stored].find((id) => ids.includes(id)) || (ids.length === 1 && ids[0]);
        if (screenId) {
            await this.openScreen(screenId);
        }
    }

    async openScreen(screenId) {
        const board = await this.call("get_board", [screenId]);
        this.state.view = "board";
        this.state.stageId = false;
        this.state.categoryId = false;
        this.state.history = [];
        this.state.tickets = [];
        this.knownLines = null;
        this.setBoard(board);
        this.channel = board.screen.channel;
        this.bus.addChannel(this.channel);
        browser.localStorage.setItem(SCREEN_KEY, String(screenId));
    }

    leaveChannel() {
        if (this.channel) {
            this.bus.deleteChannel(this.channel);
            this.channel = null;
        }
    }

    async chooseScreen() {
        this.leaveChannel();
        browser.localStorage.removeItem(SCREEN_KEY);
        this.state.view = "home";
        this.state.recent = null;
        try {
            this.state.screens = await this.call("get_screens");
        } catch (error) {
            this.onError(error);
        }
    }

    /** Back to the other apps: the screen hides the menus. */
    exit() {
        browser.location.href = "/odoo";
    }

    toggleFullscreen() {
        if (document.fullscreenElement) {
            document.exitFullscreen();
        } else {
            document.documentElement.requestFullscreen?.().catch(() => {});
        }
    }

    toggleMute() {
        this.state.muted = !this.state.muted;
        browser.localStorage.setItem(MUTE_KEY, this.state.muted ? "1" : "0");
    }

    toggleSummary() {
        this.state.summary = !this.state.summary;
        browser.localStorage.setItem(SUMMARY_KEY, this.state.summary ? "1" : "0");
    }

    // ------------------------------------------------------------------
    // Cards
    // ------------------------------------------------------------------

    setClock(now) {
        this.clockOffset = deserializeDateTime(now).toMillis() - Date.now();
    }

    setBoard(board) {
        this.lastRead = Date.now();
        this.setClock(board.now);
        this.state.screen = board.screen;
        this.state.oldTickets = board.old_tickets;
        if (!board.screen.stages.some((stage) => stage.id === this.state.stageId)) {
            this.state.stageId = false;
        }
        this.setTickets(board.tickets);
        this.goOnline();
    }

    /** Replace the cards that were read again; those that are finished are not in the answer. */
    mergeTickets(data) {
        this.setClock(data.now);
        const read = new Set(data.ticket_ids);
        const tickets = this.state.tickets.filter((ticket) => !read.has(ticket.id));
        this.setTickets([...tickets, ...data.tickets]);
        this.goOnline();
    }

    setTickets(tickets) {
        this.state.tickets = tickets.sort((a, b) => a.id - b.id);
        const lines = new Map();
        let arrived = false;
        let changed = false;
        for (const line of tickets.flatMap((ticket) => ticket.lines)) {
            lines.set(line.id, line);
            const known = this.knownLines?.get(line.id);
            if (!known) {
                arrived ||= !line.done && line.quantity > 0;
            } else {
                changed ||= line.cancelled > known.cancelled || (line.highlight && !known.highlight);
            }
        }
        // not for the cards that are there when the screen opens
        if (this.knownLines && !this.state.muted && (arrived || changed)) {
            playSound(arrived ? "order" : "change");
        }
        this.knownLines = lines;
    }

    get stages() {
        return this.state.screen.stages;
    }

    get lastStage() {
        return this.stages.at(-1);
    }

    stageIndex(stageId) {
        return Math.max(0, this.stages.findIndex((stage) => stage.id === stageId));
    }

    /** The dishes that are still on their way, in this category when one is chosen. */
    isWaiting(line) {
        return line.quantity > 0 && !line.done;
    }

    isInCategory(line) {
        return !this.state.categoryId || line.category?.[0] === this.state.categoryId;
    }

    get visibleTickets() {
        const { stageId } = this.state;
        return this.state.tickets.filter((ticket) =>
            ticket.lines.some(
                (line) =>
                    this.isInCategory(line) &&
                    (stageId ? this.isWaiting(line) && line.stage_id === stageId : this.isWaiting(line) || line.cancelled)
            )
        );
    }

    visibleLines(ticket) {
        return ticket.lines.filter((line) => this.isInCategory(line));
    }

    get stageTabs() {
        const tabs = [{ id: false, name: _t("All"), count: this.state.tickets.length }];
        for (const stage of this.stages.slice(0, -1)) {
            const count = this.state.tickets.filter((ticket) =>
                ticket.lines.some((line) => this.isWaiting(line) && line.stage_id === stage.id)
            ).length;
            tabs.push({ ...stage, count });
        }
        return tabs;
    }

    get categories() {
        const categories = new Map();
        for (const line of this.state.tickets.flatMap((ticket) => ticket.lines)) {
            if (line.category && (this.isWaiting(line) || line.cancelled)) {
                categories.set(line.category[0], line.category[1]);
            }
        }
        const result = [...categories].map(([id, name]) => ({ id, name }));
        if (this.state.categoryId && !categories.has(this.state.categoryId)) {
            result.push({ id: this.state.categoryId, name: this.categoryName });
        }
        return result.sort((a, b) => a.name.localeCompare(b.name));
    }

    chooseCategory(category) {
        this.state.categoryId = this.state.categoryId === category.id ? false : category.id;
        this.categoryName = category.name;
    }

    /** The dishes still to make over all orders: those before the ready stage. */
    get summary() {
        const ready = this.stages.findIndex((stage) => stage.is_ready);
        const limit = ready === -1 ? this.stages.length - 1 : ready;
        const dishes = new Map();
        for (const line of this.state.tickets.flatMap((ticket) => ticket.lines)) {
            if (!this.isWaiting(line) || !this.isInCategory(line) || this.stageIndex(line.stage_id) >= limit) {
                continue;
            }
            const key = `${line.product_id}|${line.name}|${line.attributes}`;
            const dish = dishes.get(key) || { key, name: line.name, attributes: line.attributes, quantity: 0, later: 0 };
            dish[line.on_hold ? "later" : "quantity"] += line.quantity;
            dishes.set(key, dish);
        }
        return [...dishes.values()].sort((a, b) => b.quantity - a.quantity || a.name.localeCompare(b.name));
    }

    quantity(value) {
        return String(Math.round(value * 1000) / 1000);
    }

    /** Milliseconds since the oldest dish that is not ready was sent; null when nothing is waiting. */
    waitingSince(ticket) {
        const dates = ticket.lines
            .filter((line) => this.isWaiting(line) && !line.on_hold && !this.isReady(line))
            .map((line) => deserializeDateTime(line.sent_date).toMillis());
        if (!dates.length) {
            return null;
        }
        let since = Math.min(...dates);
        if (ticket.preset_time) {
            // an order for later is not late before its time
            since = Math.max(since, deserializeDateTime(ticket.preset_time).toMillis());
        }
        return this.state.now + this.clockOffset - since;
    }

    isReady(line) {
        const ready = this.stages.findIndex((stage) => stage.is_ready);
        return ready !== -1 && this.stageIndex(line.stage_id) >= ready;
    }

    timer(ticket) {
        const waiting = this.waitingSince(ticket);
        if (waiting === null) {
            return ticket.lines.some((line) => this.isWaiting(line) && !line.on_hold) ? _t("Ready") : "";
        }
        if (waiting < 0) {
            return "";
        }
        const seconds = Math.floor(waiting / 1000);
        const minutes = Math.floor(seconds / 60);
        if (minutes >= 60) {
            return `${Math.floor(minutes / 60)}h${String(minutes % 60).padStart(2, "0")}`;
        }
        return `${minutes}:${String(seconds % 60).padStart(2, "0")}`;
    }

    ticketClass(ticket) {
        const waiting = this.waitingSince(ticket);
        if (waiting === null) {
            const isReady = ticket.lines.some((line) => this.isWaiting(line) && !line.on_hold);
            return isReady ? "o_om_kitchen_ready" : "o_om_kitchen_quiet";
        }
        const minutes = waiting / 60000;
        if (minutes >= this.state.screen.late_minutes) {
            return "o_om_kitchen_late";
        }
        return minutes >= this.state.screen.warning_minutes ? "o_om_kitchen_warning" : "";
    }

    presetTime(ticket) {
        const date = deserializeDateTime(ticket.preset_time);
        const isToday = date.hasSame(luxon.DateTime.now(), "day");
        return isToday ? date.toLocaleString(luxon.DateTime.TIME_SIMPLE) : formatDateTime(date, { showSeconds: false });
    }

    lineClass(line) {
        return {
            o_om_kitchen_done: line.done || !line.quantity,
            o_om_kitchen_hold: line.on_hold && !line.done,
            o_om_kitchen_new: line.highlight && !line.done,
            o_om_kitchen_is_ready: !line.done && line.quantity > 0 && this.isReady(line),
            o_om_kitchen_started: !line.done && line.quantity > 0 && !this.isReady(line) && this.stageIndex(line.stage_id) > 0,
            o_om_kitchen_pending: this.state.pending[line.id],
        };
    }

    stageName(line) {
        return this.stages[this.stageIndex(line.stage_id)].name;
    }

    // ------------------------------------------------------------------
    // Actions
    // ------------------------------------------------------------------

    /** Send the moves, and keep them to undo a mistake. */
    async move(moves, { undo = true } = {}) {
        moves = moves.filter(([lineId]) => !this.state.pending[lineId]);
        if (!moves.length) {
            return;
        }
        await this.act(
            moves.map(([lineId]) => lineId),
            async () => {
                const data = await this.call("move_lines", [this.state.screen.id, moves]);
                this.mergeTickets(data);
                if (data.skipped) {
                    this.showBanner("warning", _t("Already changed on another screen."));
                }
                if (undo && data.skipped < moves.length) {
                    this.state.history.push(moves.map(([lineId, seen, stageId]) => [lineId, stageId, seen]));
                    this.state.history.splice(0, this.state.history.length - HISTORY_LIMIT);
                }
            }
        );
    }

    async act(lineIds, callback) {
        for (const lineId of lineIds) {
            this.state.pending[lineId] = true;
        }
        try {
            await this.enqueue(callback);
        } catch (error) {
            if (error instanceof ConnectionLostError) {
                this.goOffline();
                this.showBanner("danger", _t("No connection: nothing was changed. Try again when the screen is back online."));
            } else {
                this.onError(error);
            }
        } finally {
            for (const lineId of lineIds) {
                delete this.state.pending[lineId];
            }
        }
    }

    /** One tap on a dish: the next stage. On a served one: back to the stage before. */
    tapLine(line) {
        if (!line.quantity) {
            return this.acknowledge([line]);
        }
        const index = this.stageIndex(line.stage_id);
        const next = line.done ? this.stages.at(-2) : this.stages[index + 1];
        if (next) {
            return this.move([[line.id, line.stage_id, next.id]]);
        }
    }

    /** The dishes the button of a card moves: those that are the least advanced, without the courses on hold. */
    nextLines(ticket) {
        const waiting = this.visibleLines(ticket).filter((line) => this.isWaiting(line));
        const fired = waiting.filter((line) => !line.on_hold);
        const lines = fired.length ? fired : waiting;
        const index = Math.min(...lines.map((line) => this.stageIndex(line.stage_id)));
        return lines.filter((line) => this.stageIndex(line.stage_id) === index);
    }

    nextStage(ticket) {
        const [line] = this.nextLines(ticket);
        return line && this.stages[this.stageIndex(line.stage_id) + 1];
    }

    tapTicket(ticket) {
        const next = this.nextStage(ticket);
        if (next) {
            return this.move(this.nextLines(ticket).map((line) => [line.id, line.stage_id, next.id]));
        }
        return this.acknowledge(ticket.lines);
    }

    toAcknowledge(ticket) {
        return this.visibleLines(ticket).filter((line) => line.cancelled);
    }

    acknowledge(lines) {
        const lineIds = lines.map((line) => line.id);
        return this.act(lineIds, async () => {
            this.mergeTickets(await this.call("acknowledge", [this.state.screen.id, lineIds]));
        });
    }

    undo() {
        const moves = this.state.history.pop();
        return moves && this.move(moves, { undo: false });
    }

    async openRecent() {
        try {
            this.state.recent = await this.enqueue(() => this.call("get_recent", [this.state.screen.id]));
        } catch (error) {
            this.onError(error);
        }
    }

    /** Bring a finished card back, in the stage before the last one. */
    async recall(ticket) {
        const previous = this.stages.at(-2);
        this.state.recent = null;
        await this.move(
            ticket.lines.filter((line) => line.done).map((line) => [line.id, line.stage_id, previous.id]),
            { undo: false }
        );
    }

    finishOld() {
        return this.act([], async () => this.setBoard(await this.call("finish_old", [this.state.screen.id])));
    }

    finishTime(ticket) {
        return deserializeDateTime(ticket.finish_date).toLocaleString(luxon.DateTime.TIME_SIMPLE);
    }
}

registry.category("actions").add("om_pos_kitchen.app", KitchenApp);
