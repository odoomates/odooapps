import { Component, onMounted, onWillStart, onWillUnmount, proxy, usePlugin, useProps } from "@odoo/owl";
import { BusPlugin } from "@bus/services/bus_plugin";
import { browser } from "@web/core/browser/browser";
import { deserializeDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

const COUNTER_KEY = "om_queue.counter";
const POLL_DELAY = 30000;
const POLL_DELAY_WITHOUT_BUS = 6000;

// one key per button, shown on the button
const SHORTCUTS = { n: "next", r: "recall", s: "start", d: "done", x: "no_show", t: "transfer" };

/**
 * The counter screen: choose a counter once, then call the tokens. The server decides which token is next,
 * so that two counters pressing at the same time never call the same one.
 */
export class QueueCounter extends Component {
    static template = "om_queue.Counter";

    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.bus = usePlugin(BusPlugin);
        this.state = proxy({
            view: "home",
            queues: [],
            data: null,
            transfer: null,
            busy: false,
            now: Date.now(),
        });
        this.onBusMessage = (payload) => {
            if (this.state.data && payload.queue_id === this.state.data.queue.id) {
                this.busWorks = true;
                this.reload();
            }
        };
        this.onKeydown = (ev) => this.onKey(ev);
        onWillStart(() => this.restore());
        onMounted(() => {
            this.bus.subscribe("om_queue", this.onBusMessage);
            browser.addEventListener("keydown", this.onKeydown);
            this.clock = browser.setInterval(() => (this.state.now = Date.now()), 15000);
            this.poll = browser.setInterval(() => this.onPoll(), POLL_DELAY_WITHOUT_BUS);
        });
        onWillUnmount(() => {
            this.leaveChannel();
            this.bus.unsubscribe("om_queue", this.onBusMessage);
            browser.removeEventListener("keydown", this.onKeydown);
            browser.clearInterval(this.clock);
            browser.clearInterval(this.poll);
        });
    }

    // ------------------------------------------------------------------
    // Server
    // ------------------------------------------------------------------

    async restore() {
        this.state.queues = await this.orm.call("om.queue", "get_queues", []);
        const ids = this.state.queues.flatMap((queue) => queue.counters.map((counter) => counter.id));
        const stored = Number(browser.localStorage.getItem(COUNTER_KEY));
        const counterId = [stored].find((id) => ids.includes(id)) || (ids.length === 1 && ids[0]);
        if (counterId) {
            await this.openCounter(counterId);
        }
    }

    async openCounter(counterId) {
        const data = await this.orm.call("om.queue.counter", "take", [counterId]);
        browser.localStorage.setItem(COUNTER_KEY, String(counterId));
        this.state.view = "counter";
        this.setData(data);
    }

    setData(data) {
        this.lastRead = Date.now();
        this.state.data = data;
        if (this.channel !== data.queue.channel) {
            this.leaveChannel();
            this.channel = data.queue.channel;
            this.bus.addChannel(this.channel);
        }
    }

    leaveChannel() {
        if (this.channel) {
            this.bus.deleteChannel(this.channel);
            this.channel = null;
        }
    }

    onPoll() {
        if (!this.busWorks || Date.now() - (this.lastRead || 0) >= POLL_DELAY) {
            this.reload();
        }
    }

    async reload() {
        if (this.state.view !== "counter" || this.state.busy) {
            return;
        }
        try {
            this.setData(await this.orm.silent.call("om.queue.counter", "get_counter_data", [this.counterId]));
        } catch {
            // offline for a moment: the next poll reads it again
        }
    }

    get counterId() {
        return this.state.data.counter.id;
    }

    async run(method, args = []) {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            this.setData(await this.orm.call("om.queue.counter", method, [this.counterId, ...args]));
        } finally {
            this.state.busy = false;
        }
    }

    // ------------------------------------------------------------------
    // Actions
    // ------------------------------------------------------------------

    async chooseCounter() {
        this.leaveChannel();
        browser.localStorage.removeItem(COUNTER_KEY);
        this.state.view = "home";
        this.state.data = null;
        this.state.queues = await this.orm.call("om.queue", "get_queues", []);
    }

    async callNext() {
        const before = this.state.data.token?.id;
        await this.run("call_next");
        if (!this.state.data.token || this.state.data.token.id === before) {
            this.notification.add(_t("Nobody is waiting for this counter."), { type: "info" });
        }
    }

    tokenAction(action, token = this.state.data.token) {
        if (token) {
            return this.run("token_action", [token.id, action]);
        }
    }

    openTransfer() {
        const token = this.state.data.token;
        if (token) {
            this.state.transfer = { tokenId: token.id, serviceId: token.service_id, counterId: false };
        }
    }

    async confirmTransfer() {
        const { tokenId, serviceId, counterId } = this.state.transfer;
        this.state.transfer = null;
        await this.run("token_action", [tokenId, "transfer", Number(serviceId) || false, Number(counterId) || false]);
    }

    onKey(ev) {
        if (this.state.view !== "counter" || ev.ctrlKey || ev.altKey || ev.metaKey) {
            return;
        }
        if (["INPUT", "SELECT", "TEXTAREA"].includes(ev.target.tagName) || ev.target.isContentEditable) {
            return;
        }
        if (document.querySelector(".modal")) {
            return;
        }
        const action = SHORTCUTS[ev.key.toLowerCase()];
        if (!action || !this.can(action)) {
            return;
        }
        ev.preventDefault();
        if (action === "next") {
            this.callNext();
        } else if (action === "transfer") {
            this.openTransfer();
        } else {
            this.tokenAction(action);
        }
    }

    /** Which buttons the token at the counter allows. */
    can(action) {
        const state = this.state.data?.token?.state;
        return {
            next: true,
            recall: state === "called",
            start: state === "called",
            done: state === "called" || state === "serving",
            no_show: state === "called",
            transfer: Boolean(state),
        }[action];
    }

    // ------------------------------------------------------------------
    // Display helpers
    // ------------------------------------------------------------------

    minutesSince(date) {
        if (!date) {
            return "";
        }
        const minutes = Math.max(0, Math.floor((this.state.now - deserializeDateTime(date).toMillis()) / 60000));
        return _t("%s min", minutes);
    }

    stateLabel(state) {
        return {
            waiting: _t("Waiting"),
            called: _t("Called"),
            serving: _t("Serving"),
        }[state];
    }

    colorClass(token) {
        return `o_om_queue_color_${token.color || 0}`;
    }
}

registry.category("actions").add("om_queue.counter", QueueCounter);
