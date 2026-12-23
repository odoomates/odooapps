import { Component, onMounted, onWillUnmount, proxy, signal, t, useEffect, useProps } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";

const YOUTUBE = "https://www.youtube-nocookie.com";
const YOUTUBE_ENDED = 0;
const WATCH_DELAY = 5000;
// a video that does not move for this long is skipped; YouTube may show an advertisement first
const STUCK_AFTER = { video: 20000, youtube: 75000 };
const LOW_VOLUME = 0.1;

/** One image or video, from its start to its end. A new one is made for every item. */
export class MediaItem extends Component {
    static template = "om_screen_media.MediaItem";

    props = useProps({
        item: t.object(),
        alone: t.boolean(),
        sound: t.boolean(),
        quiet: t.boolean(),
        fit: t.string(),
        onDone: t.function(),
        onWorks: t.function(),
        onFail: t.function(),
    });
    mediaRef = signal.ref();

    setup() {
        this.item = this.props.item;
        this.onMessage = (ev) => this.onYoutubeMessage(ev);
        useEffect(() => this.applySound(this.props.sound, this.props.quiet));
        onMounted(() => {
            this.applySound(this.props.sound, this.props.quiet);
            // a single image stays: nothing comes after it
            if (this.item.limit && !(this.props.alone && this.item.type === "image")) {
                this.limit = browser.setTimeout(() => this.finish(), this.item.limit * 1000);
            }
            if (this.item.type !== "image") {
                this.moved();
                this.watch = browser.setInterval(() => this.checkMoving(), WATCH_DELAY);
            }
            if (this.item.type === "youtube") {
                browser.addEventListener("message", this.onMessage);
            }
            if (this.item.type === "video") {
                this.play();
            }
        });
        onWillUnmount(() => {
            this.over = true;
            browser.clearTimeout(this.limit);
            browser.clearInterval(this.watch);
            browser.removeEventListener("message", this.onMessage);
        });
    }

    get youtubeUrl() {
        const id = this.item.youtube_id;
        const params = new URLSearchParams({
            enablejsapi: 1, autoplay: 1, mute: 1, controls: 0, disablekb: 1, fs: 0, rel: 0, playsinline: 1,
            iv_load_policy: 3, origin: browser.location.origin,
        });
        if (this.props.alone) {
            params.set("loop", 1);
            params.set("playlist", id);
        }
        return `${YOUTUBE}/embed/${id}?${params}`;
    }

    finish() {
        if (!this.over) {
            this.over = true;
            this.props.onDone();
        }
    }

    fail() {
        if (!this.over) {
            this.over = true;
            this.props.onFail();
        }
    }

    moved() {
        this.lastMove = Date.now();
    }

    checkMoving() {
        if (document.hidden) {
            this.moved();
        } else if (Date.now() - this.lastMove > STUCK_AFTER[this.item.type]) {
            this.fail();
        }
    }

    // ---- video file

    async play() {
        const video = this.mediaRef();
        try {
            await video.play();
        } catch {
            // refused with sound: every browser plays a muted video
            video.muted = true;
            video.play().catch(() => {});
        }
    }

    onTimeUpdate() {
        this.moved();
        this.props.onWorks();
    }

    // ---- YouTube: the messages of its player, so that no script of another site runs in this page

    sendYoutube(message) {
        this.mediaRef()?.contentWindow?.postMessage(JSON.stringify({ id: 1, channel: "widget", ...message }), YOUTUBE);
    }

    command(func, ...args) {
        this.sendYoutube({ event: "command", func, args });
    }

    onYoutubeLoad() {
        this.sendYoutube({ event: "listening" });
    }

    onYoutubeMessage(ev) {
        if (ev.origin !== YOUTUBE || ev.source !== this.mediaRef()?.contentWindow) {
            return;
        }
        let data;
        try {
            data = JSON.parse(ev.data);
        } catch {
            return;
        }
        if (data.event === "onReady") {
            this.applySound(this.props.sound, this.props.quiet);
            this.command("playVideo");
        } else if (data.event === "onError") {
            this.fail();
        } else if (data.info && typeof data.info === "object") {
            if (data.info.currentTime && data.info.currentTime !== this.youtubeTime) {
                this.youtubeTime = data.info.currentTime;
                this.moved();
                this.props.onWorks();
            }
            if (data.info.playerState === YOUTUBE_ENDED && !this.props.alone) {
                this.finish();
            }
        }
    }

    // ---- sound

    applySound(sound, quiet) {
        const media = this.mediaRef();
        if (!media) {
            return;
        }
        if (this.item.type === "video") {
            media.muted = !sound;
            media.volume = quiet ? LOW_VOLUME : 1;
        } else if (this.item.type === "youtube") {
            this.command(sound ? "unMute" : "mute");
            this.command("setVolume", quiet ? LOW_VOLUME * 100 : 100);
        }
    }
}

/** The media of a screen, one after the other, without end. */
export class MediaPlayer extends Component {
    static template = "om_screen_media.MediaPlayer";
    static components = { MediaItem };

    props = useProps({
        items: t.array(),
        sound: t.boolean(),
        quiet: t.boolean(),
        fit: t.string(),
        onAllFail: t.function(),
    });

    setup() {
        this.state = proxy({ key: null, index: 0, run: 0 });
        this.failures = 0;
        onWillUnmount(() => browser.clearTimeout(this.retry));
    }

    /** The item on the screen; when it was removed, the one that took its place. */
    get index() {
        const index = this.props.items.findIndex((item) => item.key === this.state.key);
        return index === -1 ? this.state.index % this.props.items.length : index;
    }

    get current() {
        return this.props.items[this.index];
    }

    next() {
        const { items } = this.props;
        const index = (this.index + 1) % items.length;
        this.state.index = index;
        this.state.key = items[index].key;
        this.state.run++;
        const after = items[(index + 1) % items.length];
        if (after.type === "image") {
            new Image().src = after.url;
        }
    }

    onWorks() {
        this.failures = 0;
    }

    onFail() {
        this.failures++;
        if (this.failures >= this.props.items.length) {
            this.props.onAllFail();
        } else {
            this.retry = browser.setTimeout(() => this.next(), 500);
        }
    }
}
