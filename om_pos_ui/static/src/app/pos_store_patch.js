import { PosStore } from "@point_of_sale/app/services/pos_store";
import { patch } from "@web/core/utils/patch";
import { browser } from "@web/core/browser/browser";
import { uiOption } from "@om_pos_ui/app/pos_ui_utils";

const RECENT_LIMIT = 8;

/**
 * Remembers the product templates last added to an order, per POS and device,
 * for the "recent" quick keys. Only ids are kept; unknown ids are skipped.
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
    omRememberProduct(productTemplate) {
        const id = productTemplate?.id;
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
    async addLineToCurrentOrder() {
        const line = await super.addLineToCurrentOrder(...arguments);
        if (line?.product_id) {
            this.omRememberProduct(line.product_id.product_tmpl_id);
        }
        return line;
    },
});
