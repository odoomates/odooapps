import { Component, onMounted, onWillStart, onWillUnmount, proxy, t, useProps } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { deserializeDateTime } from "@web/core/l10n/dates";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { playChime, soundsLocked, speak, unlockSounds } from "@om_queue/sounds";

// the bus brings the calls at once; reading the queue now and then covers a lost message or a closed bus
const POLL_DELAY = 20000;
const POLL_DELAY_WITHOUT_BUS = 4000;
const FLASH_DELAY = 8000;

/**
 * The display of the waiting room: no login, the link carries the key. It shows numbers and counters only.
 */
export class QueueDisplay extends Component {
    static template = "om_queue.Display";

    props = useProps({ queueId: t.number(), accessToken: t.string() });

    setup() {
        this.bus = useService("bus_service");
        this.state = proxy({
            data: null,
            flash: {},
            now: Date.now(),
            soundsLocked: true,
            offline: false,
        });
        this.clockOffset = 0;
        this.known = null;
        this.announcements = [];
        this.onBusMessage = (payload) => {
            if (payload.queue_id === this.props.queueId) {
                this.busWorks = true;
                this.load();
            }
        };
        this.onClick = () => {
            unlockSounds();
            browser.setTimeout(() => (this.state.soundsLocked = soundsLocked()), 300);
        };
        onWillStart(() => this.load());
        onMounted(() => {
            this.bus.subscribe("om_queue", this.onBusMessage);
            if (this.channel) {
                this.bus.addChannel(this.channel);
            }
            browser.addEventListener("pointerdown", this.onClick);
            browser.addEventListener("keydown", this.onClick);
            this.clockTimer = browser.setInterval(() => (this.state.now = Date.now()), 1000);
            this.poll = browser.setInterval(() => this.onPoll(), POLL_DELAY_WITHOUT_BUS);
            this.keepAwake();
        });
        onWillUnmount(() => {
            this.bus.unsubscribe("om_queue", this.onBusMessage);
            if (this.channel) {
                this.bus.deleteChannel(this.channel);
            }
            browser.removeEventListener("pointerdown", this.onClick);
            browser.removeEventListener("keydown", this.onClick);
            browser.clearInterval(this.clockTimer);
            browser.clearInterval(this.poll);
            this.wakeLock?.release().catch(() => {});
        });
    }

    async keepAwake() {
        try {
            this.wakeLock = await browser.navigator.wakeLock?.request("screen");
        } catch {
            // refused: the settings of the TV decide
        }
    }

    onPoll() {
        if (!this.busWorks || Date.now() - (this.lastRead || 0) >= POLL_DELAY) {
            this.load();
        }
    }

    async load() {
        if (this.loading) {
            this.reloadAfter = true;
            return;
        }
        this.loading = true;
        try {
            const data = await rpc(`/queue/${this.props.queueId}/display/${this.props.accessToken}/data`, {}, { silent: true });
            this.lastRead = Date.now();
            this.state.offline = false;
            this.setData(data);
        } catch {
            this.state.offline = true;
        } finally {
            this.loading = false;
            if (this.reloadAfter) {
                this.reloadAfter = false;
                this.load();
            }
        }
    }

    setData(data) {
        this.clockOffset = deserializeDateTime(data.now).toMillis() - Date.now();
        this.channel ??= data.queue.channel;
        // a call is new when its token was not at a counter, or was called once more
        const known = new Map(data.serving.map((token) => [token.id, token.calls]));
        if (this.known) {
            const calls = data.serving
                .filter((token) => token.state === "called" && (this.known.get(token.id) || 0) < token.calls)
                .reverse();
            for (const token of calls) {
                this.flash(token);
                this.announce(token, data.queue);
            }
        }
        this.known = known;
        this.state.data = data;
    }

    flash(token) {
        this.state.flash[token.id] = true;
        browser.setTimeout(() => delete this.state.flash[token.id], FLASH_DELAY);
    }

    /** Chime then voice, one call after the other. */
    announce(token, queue) {
        this.announcements.push({ text: token.spoken, queue });
        if (!this.announcing) {
            this.nextAnnouncement();
        }
    }

    async nextAnnouncement() {
        const next = this.announcements.shift();
        if (!next) {
            this.announcing = false;
            return;
        }
        this.announcing = true;
        if (next.queue.chime) {
            await playChime();
        }
        if (next.queue.voice && !soundsLocked()) {
            speak(next.text, next.queue.lang);
            await new Promise((resolve) => browser.setTimeout(resolve, 2500));
        }
        this.nextAnnouncement();
    }

    get main() {
        return this.state.data.serving[0];
    }

    get others() {
        return this.state.data.serving.slice(1);
    }

    get clock() {
        const zone = this.state.data.queue.tz || "local";
        return luxon.DateTime.fromMillis(this.state.now + this.clockOffset)
            .setZone(zone)
            .toLocaleString(luxon.DateTime.TIME_SIMPLE);
    }

    get date() {
        const zone = this.state.data.queue.tz || "local";
        return luxon.DateTime.fromMillis(this.state.now + this.clockOffset)
            .setZone(zone)
            .setLocale(this.state.data.queue.lang)
            .toLocaleString({ weekday: "long", day: "numeric", month: "long" });
    }

    get soundWanted() {
        const queue = this.state.data.queue;
        return (queue.chime || queue.voice) && this.state.soundsLocked;
    }

    colorClass(token) {
        return `o_om_queue_color_${token.color || 0}`;
    }

    toggleFullscreen() {
        if (document.fullscreenElement) {
            document.exitFullscreen();
        } else {
            document.documentElement.requestFullscreen?.().catch(() => {});
        }
    }
}

registry.category("public_components").add("om_queue.display", QueueDisplay);
