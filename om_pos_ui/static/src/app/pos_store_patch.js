/** @odoo-module */

import { PosStore } from "@point_of_sale/app/store/pos_store";
import { Order } from "@point_of_sale/app/store/models";
import { patch } from "@web/core/utils/patch";
import { browser } from "@web/core/browser/browser";
import { uiOption } from "@om_pos_ui/app/pos_ui_utils";

const RECENT_LIMIT = 8;

/**
 * Remembers the products last added to an order, per POS and device, for the
 * "recent" quick keys. Only ids are kept; unknown ids are skipped.
 */
patch(PosStore.prototype, {
    omRecentStorageKey() {
        return `om_pos_ui.recent.${this.config?.id}`;
    },
    omGetRecentIds() {
        if (!this.omRecentIds) {
            let ids = [];
            try {
                ids = JSON.parse(browser.localStorage.getItem(this.omRecentStorageKey()) || "[]");
            } catch {
                ids = [];
            }
            this.omRecentIds = Array.isArray(ids) ? ids.filter(Number.isInteger) : [];
        }
        return this.omRecentIds;
    },
    omRememberProduct(product) {
        const id = product?.id;
        if (!Number.isInteger(id) || !uiOption(this.config, "om_ui_quick_keys")) {
            return;
        }
        const ids = [id, ...this.omGetRecentIds().filter((x) => x !== id)].slice(0, RECENT_LIMIT);
        this.omRecentIds = ids;
        try {
            browser.localStorage.setItem(this.omRecentStorageKey(), JSON.stringify(ids));
        } catch {
            // Storage full or blocked: the list stays in memory only.
        }
    },
    omStatsStorageKey() {
        return `om_pos_ui.stats.${this.pos_session?.id}`;
    },
    /** Sales and orders validated on this device in the session, for the status bar. */
    omGetSessionStats() {
        if (!this.omSessionStats) {
            let stats = null;
            try {
                stats = JSON.parse(browser.localStorage.getItem(this.omStatsStorageKey()) || "null");
            } catch {
                stats = null;
            }
            this.omSessionStats =
                stats && typeof stats.total === "number" && Number.isInteger(stats.count)
                    ? stats
                    : { total: 0, count: 0 };
        }
        return this.omSessionStats;
    },
    omCountValidatedOrder(order) {
        const stats = this.omGetSessionStats();
        this.omSessionStats = {
            total: stats.total + (order.get_total_with_tax() || 0),
            count: stats.count + 1,
        };
        try {
            browser.localStorage.setItem(this.omStatsStorageKey(), JSON.stringify(this.omSessionStats));
        } catch {
            // Storage full or blocked: the figures stay in memory only.
        }
    },
});

patch(Order.prototype, {
    async add_product(product) {
        const result = await super.add_product(...arguments);
        this.pos?.omRememberProduct?.(product);
        return result;
    },
});
