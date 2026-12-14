/** @odoo-module */

import models from "point_of_sale.models";
import { isModernUi, uiOption } from "@om_pos_ui/js/pos_ui_utils";

const RECENT_LIMIT = 8;

function readStorage(key, fallback) {
    try {
        const value = JSON.parse(window.localStorage.getItem(key) || "null");
        return value === null ? fallback : value;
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

// The icon, image flag and order of the categories.
models.load_fields("pos.category", ["om_icon", "om_has_image", "sequence"]);
// The source location of the operation type: the stock shown on the product cards.
models.load_fields("stock.picking.type", ["default_location_src_id"]);

const posModels = models.PosModel.prototype.models;
const productModel = posModels.find((model) => model.model === "product.product");
const pickingTypeModel = posModels.find((model) => model.model === "stock.picking.type");

function addProductField(name) {
    if (!productModel.fields.includes(name)) {
        productModel.fields.push(name);
    }
}

/** The stock location whose quantities the product cards show (Modern look only), or false. */
let stockLocationId = false;

/**
 * The config is loaded before the products: the fields of the looks are added
 * to the products then, so the Odoo standard screens load nothing more.
 */
const superPickingTypeLoaded = pickingTypeModel.loaded;
pickingTypeModel.loaded = function (self, pickingTypes) {
    const result = superPickingTypeLoaded.apply(this, arguments);
    const config = self.config;
    if (isModernUi(config)) {
        // favourite star and favourites row, image of the cart lines
        addProductField("priority");
        addProductField("om_has_image");
        const location = pickingTypes[0] && pickingTypes[0].default_location_src_id;
        if (config.om_ui_style === "modern" && config.om_ui_card_stock && location) {
            // qty_available is computed for all the loaded products at once, in
            // the stock location of the POS.
            stockLocationId = location[0];
            addProductField("qty_available");
            addProductField("type");
        }
    }
    return result;
};

const superProductContext = productModel.context;
productModel.context = function () {
    const context = superProductContext.apply(this, arguments) || {};
    return stockLocationId ? { ...context, location: stockLocationId } : context;
};

/**
 * Remembers the products last added to an order, per POS and device, for the
 * "recent" quick keys, and the sales validated on this device in the session,
 * for the status bar. Only ids and figures are kept.
 */
models.PosModel = models.PosModel.extend({
    omRecentStorageKey() {
        return `om_pos_ui.recent.${this.config && this.config.id}`;
    },
    omGetRecentIds() {
        if (!this.omRecentIds) {
            const ids = readStorage(this.omRecentStorageKey(), []);
            this.omRecentIds = Array.isArray(ids) ? ids.filter(Number.isInteger) : [];
        }
        return this.omRecentIds;
    },
    omRememberProduct(product) {
        const id = product && product.id;
        if (!Number.isInteger(id) || !uiOption(this.config, "om_ui_quick_keys")) {
            return;
        }
        const ids = [id, ...this.omGetRecentIds().filter((x) => x !== id)].slice(0, RECENT_LIMIT);
        this.omRecentIds = ids;
        writeStorage(this.omRecentStorageKey(), ids);
    },
    omStatsStorageKey() {
        return `om_pos_ui.stats.${this.pos_session && this.pos_session.id}`;
    },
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
    },
    omCountValidatedOrder(order) {
        const stats = this.omGetSessionStats();
        this.omSessionStats = {
            total: stats.total + (order.get_total_with_tax() || 0),
            count: stats.count + 1,
        };
        writeStorage(this.omStatsStorageKey(), this.omSessionStats);
    },
});

const superOrder = models.Order.prototype;
models.Order = models.Order.extend({
    add_product(product) {
        const result = superOrder.add_product.apply(this, arguments);
        if (this.pos && this.pos.omRememberProduct) {
            this.pos.omRememberProduct(product);
        }
        return result;
    },
});
