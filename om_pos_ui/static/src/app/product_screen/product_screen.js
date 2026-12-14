import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { patch } from "@web/core/utils/patch";
import { reactive, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { isDashUi, isModernUi, isTouchUi, uiOption, uiStyle } from "@om_pos_ui/app/pos_ui_utils";

const FAVORITE_LIMIT = 8;
const KEYPAD_KEY = "om_pos_ui.keypad_hidden";

function readKeypadHidden() {
    try {
        return browser.localStorage.getItem(KEYPAD_KEY) === "1";
    } catch {
        return false;
    }
}

/**
 * Touch & Scan: the keypad slides in under the cart; a cashier can hide it on the device.
 * Dashboard, Clean, Dark Elegant, Big Touch and Restaurant looks: the keypad stays closed,
 * so the cart lines get the room; it opens from the keypad button or when the cashier
 * taps a line. A browser driven by automation (scripted checks) keeps it open.
 */
export const omKeypad = reactive({ hidden: readKeypadHidden(), open: false });

export function omKeypadAutomated() {
    return Boolean(browser.navigator?.webdriver);
}

/** Restaurant look: floor shown in the table rail, when the cashier picks another one. */
const rail = reactive({ floorId: false });

patch(ProductScreen.prototype, {
    setup() {
        super.setup(...arguments);
        // Owl 2: shared state is read through useState so the screen renders again on change.
        this.omKeypadState = useState(omKeypad);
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
            this.pos.scanning ||
            this.pos.selectedCategory?.id ||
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
        const floors = this.pos.models["restaurant.floor"];
        return floors ? [...floors.getAll()].sort((a, b) => (a.sequence || 0) - (b.sequence || 0)) : [];
    },
    get omFloor() {
        const floors = this.omFloors;
        return (
            floors.find((floor) => floor.id === this.omRailState.floorId) ||
            this.currentOrder?.table_id?.floor_id ||
            this.pos.currentFloor ||
            floors[0]
        );
    },
    /** Restaurant look: the tables of the floor, next to the products. */
    get omTableRail() {
        if (this.omStyle !== "restaurant" || this.ui.isSmall || !this.pos.setTableFromUi) {
            return false;
        }
        const floor = this.omFloor;
        if (!floor) {
            return false;
        }
        const current = this.currentOrder?.table_id;
        const tables = (floor.table_ids || [])
            .filter((table) => !table.parent_id && table.active !== false)
            .sort((a, b) => (a.table_number || 0) - (b.table_number || 0))
            .map((table) => ({
                table,
                id: table.id,
                label: `T${table.table_number}`,
                current: current?.id === table.id,
                busy: (table.orders || []).some((order) => !order.finalized && order.lines.length),
            }));
        return {
            floor,
            many: this.omFloors.length > 1,
            tables,
            current: current ? `T${current.table_number}` : false,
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
    omPickTable(table) {
        return this.pos.setTableFromUi(table);
    },
    get omKeypadHidden() {
        if (this.omDash) {
            return !this.omKeypadState.open && !omKeypadAutomated();
        }
        return this.omTouch && this.omKeypadState.hidden;
    },
    get omKeypadTitle() {
        return this.omKeypadHidden ? _t("Show keypad") : _t("Hide keypad");
    },
    omToggleKeypad() {
        if (this.omDash) {
            this.omKeypadState.open = this.omKeypadHidden;
            return;
        }
        this.omKeypadState.hidden = !this.omKeypadState.hidden;
        try {
            browser.localStorage.setItem(KEYPAD_KEY, this.omKeypadState.hidden ? "1" : "0");
        } catch {
            // Storage blocked: the choice lasts until the page is reloaded.
        }
    },
    omCanShowProduct(product) {
        return Boolean(product) && product.canBeDisplayed;
    },
    /**
     * Favourite products first, then the products last added on this device.
     * Shown when no search is typed, so it never hides a search result.
     */
    get omQuickKeys() {
        if (!uiOption(this.pos.config, "om_ui_quick_keys") || this.searchWord || this.pos.scanning) {
            return [];
        }
        const excluded = new Set([
            this.pos.config.tip_product_id?.id,
            ...this.pos.hiddenProductIds,
            ...(this.pos.session._pos_special_products_ids || []),
        ]);
        const products = this.pos.models["product.product"];
        const favorites = products
            .filter((p) => p.is_favorite && !excluded.has(p.id) && this.omCanShowProduct(p))
            .slice(0, FAVORITE_LIMIT);
        const seen = new Set(favorites.map((p) => p.id));
        const recent = [];
        for (const id of this.pos.omGetRecentIds()) {
            const product = products.get(id);
            if (seen.has(id) || excluded.has(id) || !this.omCanShowProduct(product)) {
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
        const category = this.pos.selectedCategory;
        if (!this.omModern || !category?.parent_id) {
            return [];
        }
        return [...category.allParents, category];
    },
    omQuickKeyImage(product) {
        return this.pos.config.show_product_images && product.image_128
            ? this.getProductImage(product)
            : false;
    },
});
