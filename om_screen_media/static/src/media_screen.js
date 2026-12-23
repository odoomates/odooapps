import { browser } from "@web/core/browser/browser";
import { proxy } from "@odoo/owl";

const RETRY_DELAY = 60000;

/**
 * Where the media and the numbers of a public screen are. The page gives the media settings of the server with
 * `setMedia`, and says when it calls a number with `call`; its template puts `classes` on the root of the screen.
 */
export class MediaScreen {
    constructor() {
        this.state = proxy({ media: null, calling: false, failed: false });
    }

    setMedia(media) {
        this.state.media = media;
    }

    destroy() {
        browser.clearTimeout(this.callTimer);
        browser.clearTimeout(this.failTimer);
    }

    /** Whether there is something to play. */
    get on() {
        const { media, failed } = this.state;
        return Boolean(media && media.layout !== "none" && media.items.length && !failed);
    }

    /** The media fill the screen now: the numbers are in the small line. */
    get isFull() {
        return this.on && this.state.media.layout === "full" && !this.state.calling;
    }

    get classes() {
        if (!this.on) {
            return "";
        }
        const { layout, position, share } = this.state.media;
        if (layout === "full") {
            return `o_om_media_full ${this.isFull ? "o_om_media_playing" : "o_om_media_calling"}`;
        }
        return `o_om_media_side o_om_media_on_${position} o_om_media_share_${share}`;
    }

    /** The numbers come back for the time set. */
    call() {
        if (!this.state.media) {
            return;
        }
        this.state.calling = true;
        browser.clearTimeout(this.callTimer);
        this.callTimer = browser.setTimeout(() => (this.state.calling = false), this.state.media.return_seconds * 1000);
    }

    /** Nothing plays, for example without internet: numbers only, and try again later. */
    onAllFail() {
        this.state.failed = true;
        browser.clearTimeout(this.failTimer);
        this.failTimer = browser.setTimeout(() => (this.state.failed = false), RETRY_DELAY);
    }
}
