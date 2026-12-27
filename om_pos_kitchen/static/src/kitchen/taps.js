import { browser } from "@web/core/browser/browser";
import { uuid } from "@web/core/utils/strings";
import { user } from "@web/core/user";
import { session } from "@web/session";

const PREFIX = "om_pos_kitchen.tap";
const BOARD_PREFIX = "om_pos_kitchen.board";
// a tap or a board of the day before says nothing about the dishes of today
const MAX_AGE = 6 * 3600 * 1000;

/**
 * The taps of one user on one screen that the server has not answered yet. Each one has its own entry on the
 * device, so that two windows of the browser never erase the taps of each other.
 */
export class KitchenTaps {
    constructor(screenId) {
        this.screenId = screenId;
        this.prefix = `${PREFIX}.${session.db}.${user.userId}.${screenId}.`;
        this.boardKey = `${BOARD_PREFIX}.${session.db}.${user.userId}`;
        this.items = [];
        this.last = 0;
    }

    /** Read the taps that were waiting when the page was closed.
     *  @returns {Object[]} those that are too old: they are not sent */
    load() {
        const taps = [];
        for (const key of storageKeys(this.prefix)) {
            try {
                taps.push(JSON.parse(browser.localStorage.getItem(key)));
            } catch {
                browser.localStorage.removeItem(key);
            }
        }
        for (const key of storageKeys(`${BOARD_PREFIX}.`)) {
            if (key !== this.boardKey) {
                // the cards somebody else saw on this device
                browser.localStorage.removeItem(key);
            }
        }
        taps.forEach((tap) => (tap.stored = true));
        taps.sort((a, b) => a.order - b.order);
        this.items = taps;
        this.last = taps.at(-1)?.order || 0;
        return taps.filter((tap) => this.isOld(tap)).map((tap) => this.remove(tap));
    }

    isOld(tap) {
        return Date.now() - tap.at > MAX_AGE;
    }

    /** @param {Object} content `moves` or `seen`, `highlighted`, and the `names` to tell the cook */
    add(content) {
        this.last = Math.max(Date.now(), this.last + 1);
        const tap = { uuid: uuid() + uuid(), at: Date.now(), order: this.last, sent: false, ...content };
        this.items.push(tap);
        this.save(tap);
        return tap;
    }

    save(tap) {
        tap.stored = store(this.prefix + tap.uuid, tap);
    }

    /** Whether another window of the same browser dealt with this tap. */
    isGone(tap) {
        return tap.stored && browser.localStorage.getItem(this.prefix + tap.uuid) === null;
    }

    /** Whether the server may have received it, from this window or another one. */
    wasSent(tap) {
        if (tap.sent || !tap.stored) {
            return tap.sent;
        }
        const saved = browser.localStorage.getItem(this.prefix + tap.uuid);
        return !saved || JSON.parse(saved).sent;
    }

    remove(tap) {
        this.items = this.items.filter((item) => item.uuid !== tap.uuid);
        browser.localStorage.removeItem(this.prefix + tap.uuid);
        return tap;
    }

    /** What the server needs of a tap. The age and not the time: the clock of a tablet can be wrong. */
    payload(tap) {
        return {
            uuid: tap.uuid,
            user_id: user.userId,
            ago: Math.max(0, (Date.now() - tap.at) / 1000),
            moves: tap.moves || [],
            seen: tap.seen || [],
            highlighted: tap.highlighted || [],
        };
    }

    // -- the last board, to open the screen without connection ------------

    saveBoard(board) {
        store(this.boardKey, { at: Date.now(), board });
    }

    static loadBoard() {
        try {
            const key = `${BOARD_PREFIX}.${session.db}.${user.userId}`;
            const saved = JSON.parse(browser.localStorage.getItem(key));
            return saved && Date.now() - saved.at < MAX_AGE ? saved : null;
        } catch {
            return null;
        }
    }
}

function storageKeys(prefix) {
    const storage = browser.localStorage;
    return Array.from({ length: storage.length }, (_, index) => storage.key(index)).filter((key) => key?.startsWith(prefix));
}

function store(key, value) {
    try {
        browser.localStorage.setItem(key, JSON.stringify(value));
        return true;
    } catch {
        // no room on the device: the taps are kept as long as the page is open
        return false;
    }
}

/**
 * The cards as they will be once the waiting taps are received, with the same rules as the server: a tap that
 * no longer fits its dish changes nothing.
 */
export function applyTaps(tickets, taps, lastStageId) {
    if (!taps.length) {
        return [...tickets];
    }
    const lines = new Map();
    const result = tickets.map((ticket) => ({
        ...ticket,
        lines: ticket.lines.map((line) => {
            const copy = { ...line };
            lines.set(line.id, copy);
            return copy;
        }),
    }));
    for (const tap of taps) {
        const highlighted = new Set(tap.highlighted);
        for (const [lineId, seen, stageId] of tap.moves || []) {
            const line = lines.get(lineId);
            if (line && line.quantity > 0 && line.stage_id === seen) {
                line.stage_id = stageId;
                line.done = stageId === lastStageId;
                line.highlight &&= !highlighted.has(lineId);
            }
        }
        for (const [lineId, cancelled] of tap.seen || []) {
            const line = lines.get(lineId);
            if (line) {
                line.cancelled = Math.max(line.cancelled - cancelled, 0);
                line.highlight &&= line.cancelled > 0 || !highlighted.has(lineId);
            }
        }
    }
    return result;
}
