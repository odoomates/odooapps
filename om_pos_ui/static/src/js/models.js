/** @odoo-module */

import { Order, PosGlobalState } from "point_of_sale.models";
import Registries from "point_of_sale.Registries";
import { uiOption } from "@om_pos_ui/js/pos_ui_utils";

const RECENT_LIMIT = 8;

function readStorage(key, fallback) {
    try {
        return JSON.parse(window.localStorage.getItem(key) || "null") ?? fallback;
    } catch {
        return fallback;
    }
}

function writeStorage(key, value) {
    try {
        window.localStorage.setItem(key, JSON.stringify(value));
    } catch {
        // Storage full or blocked: the value stays in memory only.
    }
}

/**
 * Remembers the products last added to an order, per POS and device, for the
 * "recent" quick keys, and the sales validated on this device in the session,
 * for the status bar. Only ids and figures are kept.
 */
const OmPosGlobalState = (PosGlobalState) =>
    class extends PosGlobalState {
        omRecentStorageKey() {
            return `om_pos_ui.recent.${this.config?.id}`;
        }
        omGetRecentIds() {
            if (!this.omRecentIds) {
                const ids = readStorage(this.omRecentStorageKey(), []);
                this.omRecentIds = Array.isArray(ids) ? ids.filter(Number.isInteger) : [];
            }
            return this.omRecentIds;
        }
        omRememberProduct(product) {
            const id = product?.id;
            if (!Number.isInteger(id) || !uiOption(this.config, "om_ui_quick_keys")) {
                return;
            }
            const ids = [id, ...this.omGetRecentIds().filter((x) => x !== id)].slice(0, RECENT_LIMIT);
            this.omRecentIds = ids;
            writeStorage(this.omRecentStorageKey(), ids);
        }
        omStatsStorageKey() {
            return `om_pos_ui.stats.${this.pos_session?.id}`;
        }
        /** Sales and orders validated on this device in the session, for the status bar. */
        omGetSessionStats() {
            if (!this.omSessionStats) {
                const stats = readStorage(this.omStatsStorageKey(), null);
                this.omSessionStats =
                    stats && typeof stats.total === "number" && Number.isInteger(stats.count)
                        ? stats
                        : { total: 0, count: 0 };
            }
            return this.omSessionStats;
        }
        omCountValidatedOrder(order) {
            const stats = this.omGetSessionStats();
            this.omSessionStats = {
                total: stats.total + (order.get_total_with_tax() || 0),
                count: stats.count + 1,
            };
            writeStorage(this.omStatsStorageKey(), this.omSessionStats);
        }
    };
Registries.Model.extend(PosGlobalState, OmPosGlobalState);

const OmOrder = (Order) =>
    class extends Order {
        add_product(product) {
            const result = super.add_product(...arguments);
            this.pos?.omRememberProduct?.(product);
            return result;
        }
    };
Registries.Model.extend(Order, OmOrder);
