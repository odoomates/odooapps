/** @odoo-module */

import { ProductsWidget } from "@point_of_sale/app/screens/product_screen/product_list/product_list";
import { patch } from "@web/core/utils/patch";
import { reactive, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { isDashUi, isFavorite, isModernUi, isTouchUi, uiOption, uiStyle } from "@om_pos_ui/app/pos_ui_utils";

const FAVORITE_LIMIT = 8;

/** Restaurant look: floor shown in the table rail, when the cashier picks another one. */
const rail = reactive({ floorId: false });

/**
 * The product side of the product screen: categories, favourites and recent
 * products, welcome banner and the table rail of the Restaurant look.
 */
patch(ProductsWidget.prototype, {
    setup() {
        super.setup(...arguments);
        // Owl 2: shared state is read through useState so the list renders again on change.
        this.omRailState = useState(rail);
    },
    get omModern() {
        return isModernUi(this.pos.config);
    },
    get omTouch() {
        return isTouchUi(this.pos.config);
    },
    get omDash() {
        return isDashUi(this.pos.config);
    },
    get omStyle() {
        return uiStyle(this.pos.config);
    },
    get omWelcome() {
        const config = this.pos.config;
        if (
            this.omStyle !== "dashboard" ||
            !config.om_ui_welcome ||
            this.searchWord ||
            this.pos.selectedCategoryId ||
            this.ui.isSmall
        ) {
            return false;
        }
        return {
            title: config.om_ui_welcome_title || _t("Welcome to %s", config.name),
            subtitle: config.om_ui_welcome_subtitle || _t("Fast. Simple. Powerful."),
        };
    },
    get omFloors() {
        const floors = this.pos.floors;
        return floors ? [...floors].sort((a, b) => (a.sequence || 0) - (b.sequence || 0)) : [];
    },
    get omFloor() {
        const floors = this.omFloors;
        return (
            floors.find((floor) => floor.id === this.omRailState.floorId) ||
            this.pos.table?.floor ||
            floors[0]
        );
    },
    /** Restaurant look: the tables of the floor, next to the products. */
    get omTableRail() {
        if (this.omStyle !== "restaurant" || this.ui.isSmall || !this.pos.setTable) {
            return false;
        }
        const floor = this.omFloor;
        if (!floor) {
            return false;
        }
        const current = this.pos.table;
        const tables = (floor.tables || [])
            .filter((table) => table.active !== false)
            .sort((a, b) => (a.name || "").localeCompare(b.name || "", undefined, { numeric: true }))
            .map((table) => ({
                table,
                id: table.id,
                label: table.name,
                current: current?.id === table.id,
                busy:
                    table.order_count > 0 ||
                    this.pos
                        .getTableOrders(table.id)
                        .some((order) => !order.finalized && order.get_orderlines().length),
            }));
        return {
            floor,
            many: this.omFloors.length > 1,
            tables,
            current: current ? current.name : false,
        };
    },
    omNextFloor() {
        const floors = this.omFloors;
        if (floors.length < 2) {
            return;
        }
        const index = floors.indexOf(this.omFloor);
        this.omRailState.floorId = floors[(index + 1) % floors.length].id;
    },
    /** As a tap on the table of the floor plan: the orders of the table are synced first. */
    async omPickTable(table) {
        if (this.pos.table?.id === table.id) {
            return;
        }
        await this.pos.unsetTable();
        await this.pos.setTable(table);
        const order = this.pos.get_order();
        this.pos.showScreen(order?.get_screen_data().name || "ProductScreen");
    },
    omCanShowProduct(product, shown) {
        return Boolean(product) && shown.has(product.id);
    },
    /**
     * Favourite products first, then the products last added on this device.
     * Shown when no search is typed, so it never hides a search result.
     */
    get omQuickKeys() {
        if (!uiOption(this.pos.config, "om_ui_quick_keys") || this.searchWord) {
            return [];
        }
        const db = this.pos.db;
        const shown = new Set(db.product_by_category_id[db.root_category_id] || []);
        const excluded = new Set(this.getProductListToNotDisplay().map((p) => (Array.isArray(p) ? p[0] : p)));
        const favorites = Object.values(db.product_by_id)
            .filter((p) => isFavorite(p) && !excluded.has(p.id) && this.omCanShowProduct(p, shown))
            .sort((a, b) => a.display_name.localeCompare(b.display_name))
            .slice(0, FAVORITE_LIMIT);
        const seen = new Set(favorites.map((p) => p.id));
        const recent = [];
        for (const id of this.pos.omGetRecentIds()) {
            const product = db.get_product_by_id(id);
            if (seen.has(id) || excluded.has(id) || !this.omCanShowProduct(product, shown)) {
                continue;
            }
            seen.add(id);
            recent.push(product);
        }
        return [
            ...favorites.map((product) => ({ product, kind: "favorite" })),
            ...recent.map((product) => ({ product, kind: "recent" })),
        ];
    },
    get omBreadcrumb() {
        const db = this.pos.db;
        const selectedId = this.pos.selectedCategoryId;
        if (!this.omModern || !selectedId) {
            return [];
        }
        const parents = db.get_category_ancestors_ids(selectedId).filter((id) => id !== db.root_category_id);
        if (!parents.length) {
            return [];
        }
        return [...parents, selectedId].map((id) => db.category_by_id[id]).filter(Boolean);
    },
    omQuickKeyImage(product) {
        return this.pos.show_product_images ? product.getImageUrl() : false;
    },
    omAddProduct(product) {
        return this.pos.addProductToCurrentOrder(product);
    },
});
