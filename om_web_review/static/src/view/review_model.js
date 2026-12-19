import { KeepLast } from "@web/core/utils/concurrency";
import { Model } from "@web/model/model";

/** Order of a search as the server takes it, e.g. "date desc, id". */
function orderString(orderBy) {
    return (orderBy || []).map((order) => `${order.name} ${order.asc ? "asc" : "desc"}`).join(", ");
}

/**
 * The pile of a review: the records of the search not done yet, one at a time.
 *
 * ``ids`` are the records still in the pile, ``index`` the one shown; a record leaving the pile
 * (done) is taken out of ``ids``, a skipped one stays and is remembered to review it again.
 */
export class ReviewModel extends Model {
    setup(params) {
        this.resModel = params.resModel;
        this.viewId = params.viewId || false;
        this.keepLast = new KeepLast();
        this.searchKey = null;
        this.domain = [];
        this.context = {};
        this.order = "";
        this.reset([]);
        const state = params.state;
        if (state) {
            Object.assign(this, {
                searchKey: state.searchKey,
                ids: state.ids,
                index: state.index,
                done: state.done,
                skipped: state.skipped,
                history: state.history,
            });
            this.restored = true;
        }
    }

    reset(ids) {
        this.ids = ids;
        this.index = 0;
        this.done = [];
        this.skipped = [];
        // skips in their order, to undo them
        this.history = [];
    }

    exportState() {
        const { searchKey, ids, index, done, skipped, history } = this;
        return { searchKey, ids, index, done, skipped, history };
    }

    get currentId() {
        return this.ids[this.index] || false;
    }

    get finished() {
        return this.index >= this.ids.length;
    }

    get left() {
        return Math.max(this.ids.length - this.index, 0);
    }

    get progress() {
        const total = this.done.length + this.ids.length;
        return total ? Math.round(((this.done.length + this.index) / total) * 100) : 100;
    }

    // -------------------------------------------------------------------------
    // Load
    // -------------------------------------------------------------------------

    async load(params = {}) {
        this.domain = params.domain || [];
        this.context = params.context || {};
        this.order = orderString(params.orderBy);
        const searchKey = JSON.stringify([this.domain, this.order]);
        if (this.restored && searchKey === this.searchKey) {
            // back from a form or a wizard: the record shown may be done meanwhile
            this.restored = false;
            await this.refreshCurrent();
            return;
        }
        this.restored = false;
        this.searchKey = searchKey;
        const ids = await this.keepLast.add(this.fetchPile());
        this.reset(ids);
        this.notify();
    }

    fetchPile(resIds = null) {
        return this.orm.call(this.resModel, "web_review_pile", [], {
            domain: this.domain,
            order: this.order || false,
            view_id: this.viewId,
            res_ids: resIds,
            context: this.context,
        });
    }

    /** Take the record shown out of the pile when it no longer matches the search or is done. */
    async refreshCurrent() {
        const resId = this.currentId;
        if (!resId) {
            this.notify();
            return false;
        }
        const pending = await this.fetchPile([resId]);
        const left = !pending.length && this.currentId === resId;
        if (left) {
            this.ids.splice(this.index, 1);
            this.done.push(resId);
            this.skipped = this.skipped.filter((id) => id !== resId);
            this.history = this.history.filter((entry) => entry.id !== resId);
        }
        this.notify();
        return left;
    }

    // -------------------------------------------------------------------------
    // Moves
    // -------------------------------------------------------------------------

    skip() {
        const resId = this.currentId;
        if (!resId) {
            return;
        }
        if (!this.skipped.includes(resId)) {
            this.skipped.push(resId);
        }
        this.history.push({ id: resId, index: this.index });
        this.index++;
        this.notify();
    }

    previous() {
        if (this.index > 0) {
            this.index = Math.min(this.index, this.ids.length) - 1;
            this.notify();
        }
    }

    /** Back to the last skipped record, as if it had not been skipped. */
    undoSkip() {
        const entry = this.history.pop();
        if (!entry) {
            return false;
        }
        const index = this.ids.indexOf(entry.id);
        if (index >= 0) {
            this.index = index;
        }
        this.skipped = this.skipped.filter((id) => id !== entry.id);
        this.notify();
        return true;
    }

    /** A new round with the skipped records still to review. */
    async reviewSkipped() {
        const ids = this.skipped.length ? await this.fetchPile(this.skipped) : [];
        const done = this.done;
        this.reset(ids);
        this.done = done;
        this.notify();
    }
}
