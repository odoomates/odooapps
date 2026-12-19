import { Component, onMounted, onWillStart, onWillUnmount, proxy, usePlugin, useProps } from "@odoo/owl";
import { BusPlugin } from "@bus/services/bus_plugin";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { RecordSelector } from "@web/core/record_selectors/record_selector";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

const QUEUE_KEY = "om_queue.reception_queue";
const PRINT_KEY = "om_queue.reception_print";
const POLL_DELAY = 30000;

/** The reception: one tap on a service issues the next number and prints its ticket. */
export class QueueReception extends Component {
    static template = "om_queue.Reception";
    static components = { RecordSelector };

    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.bus = usePlugin(BusPlugin);
        this.state = proxy({
            queues: [],
            data: null,
            partnerId: false,
            phone: "",
            note: "",
            priority: false,
            autoPrint: browser.localStorage.getItem(PRINT_KEY) !== "0",
            issued: null,
            busy: false,
        });
        this.onBusMessage = (payload) => {
            if (this.state.data && payload.queue_id === this.state.data.queue.id) {
                this.reload();
            }
        };
        onWillStart(() => this.restore());
        onMounted(() => {
            this.bus.subscribe("om_queue", this.onBusMessage);
            this.poll = browser.setInterval(() => this.reload(), POLL_DELAY);
        });
        onWillUnmount(() => {
            this.leaveChannel();
            this.bus.unsubscribe("om_queue", this.onBusMessage);
            browser.clearInterval(this.poll);
        });
    }

    async restore() {
        this.state.queues = await this.orm.call("om.queue", "get_queues", []);
        const ids = this.state.queues.map((queue) => queue.id);
        const stored = Number(browser.localStorage.getItem(QUEUE_KEY));
        const queueId = ids.includes(stored) ? stored : ids[0];
        if (queueId) {
            await this.openQueue(queueId);
        }
    }

    async openQueue(queueId) {
        queueId = Number(queueId);
        browser.localStorage.setItem(QUEUE_KEY, String(queueId));
        this.setData(await this.orm.call("om.queue", "get_reception", [queueId]));
    }

    setData(data) {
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

    async reload() {
        if (!this.state.data) {
            return;
        }
        try {
            this.setData(await this.orm.silent.call("om.queue", "get_reception", [this.state.data.queue.id]));
        } catch {
            // offline for a moment: the next message or poll reads it again
        }
    }

    async issue(service) {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        // opened during the click: a tab opened after the answer of the server would be blocked as a pop-up
        const ticketWindow = this.state.autoPrint ? browser.open("", "_blank") : null;
        try {
            const token = await this.orm.call("om.queue", "issue_from_reception", [
                this.state.data.queue.id,
                service.id,
                this.state.partnerId || false,
                this.state.phone || false,
                this.state.priority,
                this.state.note || false,
            ]);
            this.state.issued = token;
            Object.assign(this.state, { partnerId: false, phone: "", note: "", priority: false });
            this.notification.add(_t("Token %s issued", token.number), { type: "success" });
            if (ticketWindow) {
                ticketWindow.location.href = this.ticketUrl(token);
            }
            await this.reload();
        } catch (error) {
            ticketWindow?.close();
            throw error;
        } finally {
            this.state.busy = false;
        }
    }

    /** The ticket as a PDF of 80 mm in a new tab, for the receipt printer. */
    print(token) {
        browser.open(this.ticketUrl(token), "_blank");
    }

    ticketUrl(token) {
        return `/report/pdf/om_queue.report_om_queue_token/${token.id}`;
    }

    toggleAutoPrint() {
        this.state.autoPrint = !this.state.autoPrint;
        browser.localStorage.setItem(PRINT_KEY, this.state.autoPrint ? "1" : "0");
    }

    colorClass(item) {
        return `o_om_queue_color_${item.color || 0}`;
    }

    stateLabel(state) {
        return {
            waiting: _t("Waiting"),
            called: _t("Called"),
            serving: _t("Serving"),
            done: _t("Done"),
            no_show: _t("No-Show"),
            cancelled: _t("Cancelled"),
        }[state];
    }
}

registry.category("actions").add("om_queue.reception", QueueReception);
