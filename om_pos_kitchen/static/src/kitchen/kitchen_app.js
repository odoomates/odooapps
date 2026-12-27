import { Component, onMounted, onWillStart, onWillUnmount, proxy, usePlugin, useProps } from "@odoo/owl";
import { BusPlugin } from "@bus/services/bus_plugin";
import { browser } from "@web/core/browser/browser";
import { deserializeDateTime, formatDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { ConnectionLostError } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { keyAction, keyName } from "./keys";
import { playSound, soundsLocked, unlockSounds } from "./sounds";
import { KitchenStatistics } from "./statistics";
import { applyTaps, KitchenTaps } from "./taps";

const MODEL = "om.pos.kitchen.screen";
const SCREEN_KEY = "om_pos_kitchen.screen";
const MUTE_KEY = "om_pos_kitchen.muted";
const SUMMARY_KEY = "om_pos_kitchen.summary";
// the bus says what changed; reading everything again now and then covers a message that was lost
const POLL_DELAY = 45000;
const POLL_DELAY_WITHOUT_BUS = 8000;
const RETRY_DELAY = 5000;
const HISTORY_LIMIT = 20;
const REFUSED_LIMIT = 8;
// a request without any answer is a lost connection as well
const TIMEOUT = 20000;
// two taps on one dish within this time are one tap of a wet finger
const DOUBLE_TAP = 400;
// a tap the server still did not answer after this time is shown as waiting
const SLOW = 2000;
// a tap that gets no answer while everything else does is given up
const MAX_TRIES = 5;

/**
 * The kitchen screen: choose a screen once, then its cards. The server holds the truth: a tap sends what the
 * cook saw and what he wants, and every tablet reads the cards that changed. A tap shows at once and waits on
 * the device until the server has answered it: `base` is what the server said, `state.tickets` what it will be
 * with the waiting taps.
 */
export class KitchenApp extends Component {
    static template = "om_pos_kitchen.App";
    static components = { KitchenStatistics };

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
            loginLost: false,
            banner: null,
            failures: [],
            refused: [],
            waiting: { count: 0, since: 0, lines: {} },
            selected: null,
            help: false,
            statistics: false,
            history: [],
            now: Date.now(),
        });
        this.base = [];
        this.tapped = {};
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
            // the selection is for the keyboard
            this.state.selected = null;
            // the browser needs a moment to start the sound
            browser.setTimeout(() => (this.state.soundsLocked = soundsLocked()), 300);
        };
        this.onKeydown = (ev) => this.onKey(ev);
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
            browser.addEventListener("keydown", this.onKeydown, true);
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
            browser.removeEventListener("keydown", this.onKeydown, true);
            document.removeEventListener("visibilitychange", this.onVisible);
            browser.clearInterval(this.clock);
            browser.clearInterval(this.poll);
            browser.clearTimeout(this.retry);
            browser.clearTimeout(this.bannerTimer);
            browser.clearTimeout(this.boardTimer);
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
        const request = this.orm.silent.call(MODEL, method, args);
        let timer;
        const timeout = new Promise((resolve, reject) => {
            timer = browser.setTimeout(() => {
                request.abort?.(false);
                reject(new ConnectionLostError(method));
            }, TIMEOUT);
        });
        return Promise.race([request, timeout]).finally(() => browser.clearTimeout(timer));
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
            const { taps } = this;
            try {
                const board = await this.call("get_board", [taps.screenId]);
                if (taps === this.taps) {
                    this.setBoard(board);
                }
            } catch (error) {
                this.onError(error);
            }
        });
        return this.reloading;
    }

    onError(error) {
        if (error instanceof ConnectionLostError) {
            this.goOffline();
        } else if (this.isLoginLost(error)) {
            this.loseLogin("expired");
        } else {
            // refused, but the server is there
            this.state.offlineSince = null;
            this.showBanner("danger", this.errorMessage(error));
        }
    }

    errorMessage(error) {
        return error?.data?.message || error?.message || String(error);
    }

    /** Whether tapping goes on without the server, for one reason or the other. */
    get isPaused() {
        return Boolean(this.state.offlineSince || this.state.loginLost);
    }

    get userName() {
        return user.name;
    }

    isLoginLost(error) {
        return error?.exceptionName === "odoo.http.session.SessionExpiredException";
    }

    /** The server is there, but not for this user: the taps wait until he is logged in again, here or in another
     *  window of the browser. */
    loseLogin(reason) {
        this.state.offlineSince = null;
        this.state.loginLost = reason;
        this.retryLater();
    }

    login() {
        browser.location.reload();
    }

    goOffline() {
        this.state.offlineSince ??= Date.now();
        this.retryLater();
    }

    retryLater() {
        browser.clearTimeout(this.retry);
        this.retry = browser.setTimeout(
            () => (this.state.view === "board" ? this.reload() : this.restoreScreen()),
            RETRY_DELAY
        );
    }

    /** The server answered: say it when the screen was offline, the cook may have missed something. */
    goOnline() {
        if (!this.state.offlineSince) {
            this.flush();
            return;
        }
        const minutes = Math.max(1, Math.round((Date.now() - this.state.offlineSince) / 60000));
        this.state.offlineSince = null;
        browser.clearTimeout(this.retry);
        this.showBanner("success", _t("Back online after %s min without connection. All orders were read again.", minutes));
        this.flush();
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
        const { taps } = this;
        this.enqueue(async () => {
            try {
                const data = await this.call("get_tickets", [taps.screenId, payload.ticket_ids]);
                if (taps === this.taps) {
                    this.mergeTickets(data);
                }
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
        try {
            this.state.screens = await this.call("get_screens");
            const ids = this.state.screens.map((screen) => screen.id);
            const screenId = [asked, stored].find((id) => ids.includes(id)) || (ids.length === 1 && ids[0]);
            this.state.offlineSince = null;
            if (screenId) {
                await this.openScreen(screenId);
            }
        } catch (error) {
            const isLost = error instanceof ConnectionLostError;
            if (!isLost && !this.isLoginLost(error)) {
                throw error;
            }
            this.openSavedScreen(asked || stored);
            this.onError(error);
        }
    }

    async openScreen(screenId) {
        const board = await this.call("get_board", [screenId]);
        this.startScreen(board.screen);
        this.setBoard(board);
    }

    /** Without connection: the cards as they were, and the taps that wait. */
    openSavedScreen(screenId) {
        const saved = KitchenTaps.loadBoard();
        if (!saved || saved.board.screen.id !== screenId) {
            return;
        }
        this.startScreen(saved.board.screen);
        this.clockOffset = saved.board.clockOffset;
        this.state.oldTickets = saved.board.oldTickets;
        this.state.offlineSince = saved.at;
        this.setTickets(saved.board.tickets);
    }

    startScreen(screen) {
        this.leaveChannel();
        browser.clearTimeout(this.boardTimer);
        this.state.view = "board";
        this.state.screen = screen;
        this.state.stageId = false;
        this.state.categoryId = false;
        this.state.selected = null;
        this.state.refused = [];
        this.state.tickets = [];
        this.base = [];
        this.knownLines = null;
        this.taps = new KitchenTaps(screen.id);
        const old = this.taps.load();
        if (old.length) {
            this.refuse(_t("Taps older than 6 hours were not sent: %s", this.tapNames(old)));
        }
        this.state.history = this.taps.items.filter((tap) => tap.undo).map(({ uuid, moves }) => ({ uuid, moves }));
        this.channel = screen.channel;
        this.bus.addChannel(this.channel);
        browser.localStorage.setItem(SCREEN_KEY, String(screen.id));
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
        if (board.user_id !== user.userId) {
            // somebody else logged in, in another window of this browser
            this.loseLogin("other");
            return;
        }
        if (this.state.loginLost) {
            this.state.loginLost = false;
            this.showBanner("success", _t("You are logged in again. All orders were read again."));
        }
        this.setClock(board.now);
        this.state.screen = board.screen;
        this.state.oldTickets = board.old_tickets;
        if (!board.screen.stages.some((stage) => stage.id === this.state.stageId)) {
            this.state.stageId = false;
        }
        this.setTickets(board.tickets);
        this.goOnline();
    }

    /** Kept on the device, to open the screen again without connection. */
    keepBoard() {
        const { taps } = this;
        browser.clearTimeout(this.boardTimer);
        this.boardTimer = browser.setTimeout(() => {
            if (!this.isPaused) {
                taps.saveBoard({
                    screen: this.state.screen, tickets: this.base,
                    oldTickets: this.state.oldTickets, clockOffset: this.clockOffset,
                });
            }
        }, 500);
    }

    /** Replace the cards that were read again; those that are finished are not in the answer. */
    mergeTickets(data) {
        this.setClock(data.now);
        const read = new Set(data.ticket_ids);
        const tickets = this.base.filter((ticket) => !read.has(ticket.id));
        this.setTickets([...tickets, ...data.tickets]);
        this.goOnline();
    }

    setTickets(tickets) {
        this.base = tickets.sort((a, b) => a.id - b.id);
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
        this.refresh();
        this.keepBoard();
    }

    /** Show the cards with the taps that wait. */
    refresh() {
        const taps = this.taps.items;
        this.state.tickets = applyTaps(this.base, taps, this.lastStage.id);
        const lineIds = taps.flatMap((tap) => [...(tap.moves || []), ...(tap.seen || [])]).map(([lineId]) => lineId);
        this.state.waiting = {
            count: taps.length,
            since: taps[0]?.at || 0,
            lines: Object.fromEntries(lineIds.map((lineId) => [lineId, true])),
        };
        this.keepSelection();
    }

    /** Taps that wait are only worth a word when the connection is lost or slow. */
    get showsWaiting() {
        const { count, since } = this.state.waiting;
        return count > 0 && (this.isPaused || this.state.now - since > SLOW);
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

    isOpen(ticket) {
        return ticket.lines.some((line) => this.isWaiting(line) || line.cancelled);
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
        const tabs = [{ id: false, name: _t("All"), count: this.state.tickets.filter((ticket) => this.isOpen(ticket)).length }];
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

    cardClass(ticket) {
        const { selected } = this.state;
        const isSelected = selected?.ticketId === ticket.id && !selected.lineId;
        return `${this.ticketClass(ticket)} ${isSelected ? "o_om_kitchen_selected" : ""}`;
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
            o_om_kitchen_selected: this.state.selected?.lineId === line.id,
        };
    }

    stageName(line) {
        return this.stages[this.stageIndex(line.stage_id)].name;
    }

    // ------------------------------------------------------------------
    // Actions
    // ------------------------------------------------------------------

    /** Show the moves at once, send them, and keep them to undo a mistake. */
    move(moves, { undo = true, tickets = this.state.tickets } = {}) {
        const now = Date.now();
        moves = undo ? moves.filter(([lineId]) => now - (this.tapped[lineId] || 0) > DOUBLE_TAP) : moves;
        if (!moves.length) {
            return;
        }
        for (const [lineId] of moves) {
            this.tapped[lineId] = now;
        }
        const tap = this.addTap({ moves, undo }, moves.map(([lineId]) => lineId), tickets);
        if (undo) {
            this.state.history.push({ uuid: tap.uuid, moves });
            this.state.history.splice(0, this.state.history.length - HISTORY_LIMIT);
        }
        return this.flush();
    }

    addTap(content, lineIds, tickets) {
        const names = {};
        const highlighted = [];
        for (const ticket of tickets) {
            for (const line of ticket.lines.filter((line) => lineIds.includes(line.id))) {
                names[line.id] = `${line.name} (${ticket.label})`;
                if (line.highlight) {
                    highlighted.push(line.id);
                }
            }
        }
        const tap = this.taps.add({ ...content, names, highlighted });
        this.refresh();
        return tap;
    }

    /** Send the taps that wait, in their order. */
    flush() {
        const { taps } = this;
        if (this.flushing === taps || this.isPaused || !taps?.items.length) {
            return;
        }
        this.flushing = taps;
        return this.enqueue(async () => {
            try {
                while (taps.items.length && (await this.sendTap(taps, taps.items[0]))) {
                    // the next one
                }
            } finally {
                if (this.flushing === taps) {
                    this.flushing = null;
                }
            }
        });
    }

    /** @returns {boolean} whether the tap is dealt with; only a lost connection keeps it, and those behind it */
    async sendTap(taps, tap) {
        const isShown = () => taps === this.taps;
        if (taps.isOld(tap)) {
            taps.remove(tap);
            this.refuse(_t("Taps older than 6 hours were not sent: %s", this.tapNames([tap])));
            this.forget(tap);
            if (isShown()) {
                this.refresh();
            }
            return true;
        }
        if (taps.isGone(tap)) {
            // another window of this browser sent it or took it back
            taps.remove(tap);
            this.reload();
            return true;
        }
        const { sent, tries } = tap;
        const waitForLogin = (reason) => {
            // the server did not look at it
            Object.assign(tap, { sent, tries });
            taps.save(tap);
            this.loseLogin(reason);
            return false;
        };
        const wasLate = Date.now() - tap.at > SLOW;
        tap.sent = true;
        tap.tries = (tap.tries || 0) + 1;
        taps.save(tap);
        let data;
        try {
            data = await this.call("send_tap", [taps.screenId, taps.payload(tap)]);
        } catch (error) {
            if (this.isLoginLost(error)) {
                return waitForLogin("expired");
            }
            const isLost = error instanceof ConnectionLostError;
            if (isLost && tap.tries < MAX_TRIES) {
                this.goOffline();
                return false;
            }
            taps.remove(tap);
            const reason = isLost ? _t("the server did not answer") : this.errorMessage(error);
            this.refuse(_t("%(dishes)s: not done, %(reason)s", { dishes: this.tapNames([tap]), reason }));
            this.forget(tap);
            if (isShown()) {
                this.refresh();
                this.reload();
            }
            return true;
        }
        if (data.other_user) {
            return waitForLogin("other");
        }
        taps.remove(tap);
        const skipped = Object.entries(data.skipped).map(([lineId, reason]) =>
            reason === "cancelled"
                ? _t("%s was cancelled", tap.names[lineId] || _t("A dish"))
                : _t("%s was already changed on another screen", tap.names[lineId] || _t("A dish"))
        );
        if (skipped.length) {
            const message = _t("Not done: %s", skipped.join(", "));
            if (wasLate) {
                this.refuse(message);
            } else {
                this.showBanner("warning", message);
            }
            this.forget(tap, Object.keys(data.skipped).map(Number));
        }
        if (isShown()) {
            this.mergeTickets(data);
        }
        return true;
    }

    tapNames(taps) {
        return [...new Set(taps.flatMap((tap) => Object.values(tap.names || {})))].join(", ");
    }

    /** Something the cook believes is done, and is not: it stays until it was read. */
    refuse(message) {
        this.state.refused.push(message);
        this.state.refused.splice(0, this.state.refused.length - REFUSED_LIMIT);
    }

    /** What was not done cannot be undone. */
    forget(tap, lineIds) {
        const entry = this.state.history.find(({ uuid }) => uuid === tap.uuid);
        if (entry) {
            entry.moves = lineIds ? entry.moves.filter(([lineId]) => !lineIds.includes(lineId)) : [];
            this.state.history = this.state.history.filter(({ moves }) => moves.length);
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
        lines = lines.filter((line) => line.cancelled || line.highlight);
        if (!lines.length) {
            return;
        }
        this.addTap(
            { seen: lines.map((line) => [line.id, line.cancelled]) },
            lines.map((line) => line.id),
            this.state.tickets
        );
        return this.flush();
    }

    undo() {
        const entry = this.state.history.pop();
        if (!entry) {
            return;
        }
        const tap = this.taps.items.find(({ uuid }) => uuid === entry.uuid);
        if (tap && !this.taps.wasSent(tap)) {
            // it did not leave the tablet yet: nobody has to know
            this.taps.remove(tap);
            this.refresh();
            return;
        }
        return this.move(entry.moves.map(([lineId, seen, stageId]) => [lineId, stageId, seen]), { undo: false });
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
            { undo: false, tickets: [ticket] }
        );
    }

    /** The last finished card, for a keyboard: the server knows which one it is. */
    async recallLast() {
        if (this.isPaused) {
            this.showBanner("warning", _t("Finished orders cannot be brought back without connection."));
            return;
        }
        try {
            const [ticket] = await this.enqueue(() => this.call("get_recent", [this.state.screen.id]));
            if (ticket) {
                await this.recall(ticket);
            }
        } catch (error) {
            this.onError(error);
        }
    }

    async finishOld() {
        const { taps } = this;
        try {
            const board = await this.enqueue(() => this.call("finish_old", [taps.screenId]));
            if (taps === this.taps) {
                this.setBoard(board);
            }
        } catch (error) {
            this.onError(error);
        }
    }

    loadStatistics(day) {
        return this.call("get_statistics", [this.state.screen.id, day]);
    }

    // ------------------------------------------------------------------
    // Keyboard and bump bar
    // ------------------------------------------------------------------

    onKey(ev) {
        const { view, recent, help, statistics } = this.state;
        if (view !== "board" || document.querySelector(".modal")) {
            return;
        }
        const action = keyAction(ev, this.state.screen.keys);
        const isOpen = recent || help || statistics;
        if (ev.key === "Escape" || (help && action === "help")) {
            Object.assign(this.state, { recent: null, help: false, statistics: false });
            if (!isOpen) {
                this.state.selected = null;
            }
            return;
        }
        if (!action || isOpen) {
            return;
        }
        ev.preventDefault();
        ev.stopPropagation();
        const steps = { next_card: [1, 0], previous_card: [-1, 0], next_dish: [0, 1], previous_dish: [0, -1] };
        if (steps[action]) {
            this.select(...steps[action]);
        } else if (!ev.repeat) {
            this.runKey(action);
        }
    }

    runKey(action) {
        switch (action) {
            case "next_stage":
                return this.tapSelected();
            case "undo":
                return this.undo();
            case "recall":
                return this.recallLast();
            case "summary":
                return this.toggleSummary();
            case "help":
                this.state.help = true;
        }
    }

    get helpKeys() {
        const labels = {
            next_card: _t("Next order"),
            previous_card: _t("Previous order"),
            next_dish: _t("Next dish"),
            previous_dish: _t("Previous dish, then the whole order"),
            next_stage: _t("Next stage of the selected dish or order"),
            undo: _t("Undo the last tap"),
            recall: _t("Bring back the last finished order"),
            summary: _t("Dishes to make"),
            help: _t("Show or hide this list"),
        };
        return Object.entries(this.state.screen.keys || {}).map(([id, key]) => ({ id, key: keyName(key), label: labels[id] }));
    }

    /** Move the selection by cards or by dishes. A card without a selected dish is selected as a whole. */
    select(cards, dishes) {
        const tickets = this.visibleTickets;
        if (!tickets.length) {
            this.state.selected = null;
            return;
        }
        const { selected } = this.state;
        let index = tickets.findIndex((ticket) => ticket.id === selected?.ticketId);
        let lineId = false;
        if (index === -1) {
            index = 0;
        } else if (cards) {
            index = Math.min(Math.max(index + cards, 0), tickets.length - 1);
        } else {
            const lines = this.visibleLines(tickets[index]);
            const position = lines.findIndex((line) => line.id === selected.lineId) + dishes;
            lineId = position < 0 ? false : lines[Math.min(position, lines.length - 1)].id;
        }
        this.state.selected = { ticketId: tickets[index].id, lineId, index };
        this.showSelection();
    }

    showSelection() {
        browser.requestAnimationFrame(() =>
            document.querySelector(".o_om_kitchen_line.o_om_kitchen_selected, .o_om_kitchen_card.o_om_kitchen_selected")
                ?.scrollIntoView({ block: "nearest" })
        );
    }

    /** The selected card left the screen: the one that took its place is selected. */
    keepSelection() {
        const { selected } = this.state;
        const tickets = selected && this.visibleTickets;
        if (!selected || tickets.some((ticket) => ticket.id === selected.ticketId)) {
            return;
        }
        const index = Math.min(selected.index, tickets.length - 1);
        this.state.selected = tickets.length ? { ticketId: tickets[index].id, lineId: false, index } : null;
        this.selectionMoved = Date.now();
        this.showSelection();
    }

    tapSelected() {
        const ticket = this.visibleTickets.find(({ id }) => id === this.state.selected?.ticketId);
        if (!ticket) {
            return this.select(0, 0);
        }
        if (Date.now() - (this.selectionMoved || 0) < DOUBLE_TAP) {
            // this card was selected an instant ago: the key was for the one before
            return;
        }
        const line = this.visibleLines(ticket).find(({ id }) => id === this.state.selected.lineId);
        if (!line) {
            return this.tapTicket(ticket);
        }
        const result = this.tapLine(line);
        const lines = this.visibleLines(this.state.tickets.find(({ id }) => id === ticket.id) || ticket);
        const now = lines.find(({ id }) => id === line.id);
        if (!line.done && now?.done && this.state.selected?.ticketId === ticket.id) {
            // on to the next dish, so that the same key does not bring this one back
            this.state.selected.lineId = lines.find((other) => this.isWaiting(other))?.id || false;
            this.selectionMoved = Date.now();
        }
        return result;
    }

    finishTime(ticket) {
        return deserializeDateTime(ticket.finish_date).toLocaleString(luxon.DateTime.TIME_SIMPLE);
    }
}

registry.category("actions").add("om_pos_kitchen.app", KitchenApp);
