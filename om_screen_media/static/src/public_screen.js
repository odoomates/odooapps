import { Component, onMounted, onWillStart, onWillUnmount, proxy, t, useProps } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { deserializeDateTime } from "@web/core/l10n/dates";
import { rpc } from "@web/core/network/rpc";
import { useService } from "@web/core/utils/hooks";
import { MediaPlayer } from "./media_player";
import { MediaScreen } from "./media_screen";
import { playChime, soundsLocked, speak, unlockSounds } from "./sounds";

// the bus brings the calls at once; reading the server now and then covers a lost message or a closed bus
const POLL_DELAY = 20000;
const POLL_DELAY_WITHOUT_BUS = 4000;
const FLASH_DELAY = 8000;

/**
 * A public screen on a TV: no login, the link carries the key. A screen gives its address (`url`), its type of
 * bus message (`busType`) and what it does with new data (`onData`). Its data have the settings of the screen
 * (`screen`: channel, lang, tz, chime, voice), the `media` and the time of the server (`now`).
 */
export class PublicScreen extends Component {
    static components = { MediaPlayer };

    props = useProps({ screenId: t.number(), accessToken: t.string() });

    setup() {
        this.bus = useService("bus_service");
        this.state = proxy({
            data: null,
            flash: {},
            now: Date.now(),
            soundsLocked: true,
            offline: false,
            announcing: false,
        });
        this.media = new MediaScreen();
        this.clockOffset = 0;
        this.announcements = [];
        this.onBusMessage = (payload) => {
            if (payload.screen_id === this.props.screenId) {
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
            this.bus.subscribe(this.busType, this.onBusMessage);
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
            this.bus.unsubscribe(this.busType, this.onBusMessage);
            if (this.channel) {
                this.bus.deleteChannel(this.channel);
            }
            browser.removeEventListener("pointerdown", this.onClick);
            browser.removeEventListener("keydown", this.onClick);
            browser.clearInterval(this.clockTimer);
            browser.clearInterval(this.poll);
            this.media.destroy();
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
            const data = await rpc(this.url, {}, { silent: true });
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
        this.channel ??= data.screen.channel;
        this.media.setMedia(data.media);
        this.onData(data);
        this.state.data = data;
    }

    /** Show a new call: it flashes, the numbers come back over the media, and it is said aloud. */
    call(record, screen) {
        this.state.flash[record.id] = true;
        browser.setTimeout(() => delete this.state.flash[record.id], FLASH_DELAY);
        this.media.call();
        this.announcements.push({ text: record.spoken, screen });
        if (!this.state.announcing) {
            this.nextAnnouncement();
        }
    }

    /** Chime then voice, one call after the other. */
    async nextAnnouncement() {
        const next = this.announcements.shift();
        if (!next) {
            this.state.announcing = false;
            return;
        }
        this.state.announcing = true;
        if (next.screen.chime) {
            await playChime();
        }
        if (next.screen.voice && !soundsLocked()) {
            speak(next.text, next.screen.lang);
            await new Promise((resolve) => browser.setTimeout(resolve, 2500));
        }
        this.nextAnnouncement();
    }

    get localTime() {
        const zone = this.state.data.screen.tz || "local";
        return luxon.DateTime.fromMillis(this.state.now + this.clockOffset).setZone(zone);
    }

    get clock() {
        return this.localTime.toLocaleString(luxon.DateTime.TIME_SIMPLE);
    }

    get date() {
        return this.localTime
            .setLocale(this.state.data.screen.lang)
            .toLocaleString({ weekday: "long", day: "numeric", month: "long" });
    }

    get soundWanted() {
        const { screen, media } = this.state.data;
        return (screen.chime || screen.voice || (this.media.on && media.sound)) && this.state.soundsLocked;
    }

    toggleFullscreen() {
        if (document.fullscreenElement) {
            document.exitFullscreen();
        } else {
            document.documentElement.requestFullscreen?.().catch(() => {});
        }
    }
}
