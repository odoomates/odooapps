/** @odoo-module */

import PosComponent from "point_of_sale.PosComponent";
import ProductList from "point_of_sale.ProductList";
import ProductsWidget from "point_of_sale.ProductsWidget";
import Registries from "point_of_sale.Registries";
import core from "web.core";
import { identifyError, posbus } from "point_of_sale.utils";
import { ConnectionAbortedError, ConnectionLostError } from "@web/core/network/rpc_service";
import {
    isDashUi,
    isFavorite,
    isModernUi,
    productImageUrl,
    selectedCategoryId,
    setSelectedCategoryId,
    shared,
    uiOption,
    uiStyle,
    useOrderWatch,
    useShared,
} from "@om_pos_ui/js/pos_ui_utils";

const _t = core._t;
const { onMounted, onPatched, onWillUnmount, useRef } = owl.hooks;

const FAVORITE_LIMIT = 8;

/** The product search of the top bar, read by the product list. */
export const omSearch = shared({ word: "" });

/** Restaurant look: floor shown in the table rail, when the cashier picks another one. */
const rail = shared({ floorId: false });

/**
 * Product search of the top bar of the looks. It keeps the word in `omSearch`;
 * the product list reads it as its search word.
 */
class OmTopSearch extends PosComponent {
    setup() {
        super.setup();
        this.search = useShared(omSearch);
        this.inputRef = useRef("input");
        let timer = null;
        this.onInput = (ev) => {
            clearTimeout(timer);
            const value = ev.target.value;
            timer = setTimeout(() => {
                omSearch.word = value;
            }, 250);
        };
        // The input keeps what is typed; a word set elsewhere (clear, product
        // information popup) is written in it.
        const syncInput = () => {
            const input = this.inputRef.el;
            if (input && input.value !== omSearch.word && document.activeElement !== input) {
                input.value = omSearch.word;
            }
        };
        onMounted(() => {
            syncInput();
            // The "search" link of the product information popup.
            posbus.on("search-product-from-info-popup", this, (name) => {
                setSelectedCategoryId(this.env.pos, 0);
                clearTimeout(timer);
                omSearch.word = name;
                if (this.inputRef.el) {
                    this.inputRef.el.value = name;
                }
            });
        });
        onPatched(syncInput);
        onWillUnmount(() => {
            clearTimeout(timer);
            posbus.off("search-product-from-info-popup", this);
        });
    }
    onKeyUp(ev) {
        if (ev.key === "Enter" && ev.target.value) {
            omSearch.word = ev.target.value;
            posbus.trigger("om-search-enter");
        } else if (ev.key === "Escape") {
            this.clear();
        }
    }
    clear() {
        omSearch.word = "";
        if (this.inputRef.el) {
            this.inputRef.el.value = "";
        }
    }
}
OmTopSearch.template = "om_pos_ui.TopSearch";
Registries.Component.add(OmTopSearch);

/**
 * The categories of the looks: the top categories, with the children of the
 * selected one under them, as a list (the sidebar or the top bar).
 */
class OmCategoryList extends PosComponent {
    get omDash() {
        return isDashUi(this.env.pos.config);
    }
    get omStyle() {
        return uiStyle(this.env.pos.config);
    }
    get omAllSelected() {
        return !selectedCategoryId(this.env.pos);
    }
    omShowImage(category) {
        return Boolean(category.omImg) && !this.omDash && !this.env.isMobile;
    }
    /** Greeting card and shortcut tiles under the categories of the sidebar looks. */
    get omSidebarExtras() {
        return this.omDash && ["dashboard", "clean", "elegant"].includes(this.omStyle) && !this.env.isMobile;
    }
    get omShowGreeting() {
        return this.omSidebarExtras && this.env.pos.config.om_ui_welcome;
    }
    get omCompanyName() {
        return (this.env.pos.company && this.env.pos.company.name) || this.env.pos.config.name;
    }
    select(id) {
        setSelectedCategoryId(this.env.pos, id);
    }
    omOpenOrders() {
        this.showScreen("TicketScreen");
    }
    omSelectCustomer() {
        posbus.trigger("om-select-customer");
    }
    omMore() {
        posbus.trigger("om-show-more");
    }
}
OmCategoryList.template = "om_pos_ui.CategoryList";
Registries.Component.add(OmCategoryList);

/**
 * Favourite products first, then the products last added on this device, as a
 * row above the products. Shown when no search is typed, so it never hides a
 * search result. Re-rendered with the order: a product added becomes recent.
 */
class OmQuickKeys extends PosComponent {
    setup() {
        super.setup();
        useOrderWatch();
        useShared(omSearch);
    }
    get keys() {
        const pos = this.env.pos;
        if (!uiOption(pos.config, "om_ui_quick_keys") || (omSearch.word || "").trim()) {
            return [];
        }
        const db = pos.db;
        const shown = new Set(db.product_by_category_id[db.root_category_id] || []);
        const canShow = (product) => Boolean(product) && shown.has(product.id);
        const favorites = Object.values(db.product_by_id)
            .filter((p) => isFavorite(p) && canShow(p))
            .sort((a, b) => a.display_name.localeCompare(b.display_name))
            .slice(0, FAVORITE_LIMIT);
        const seen = new Set(favorites.map((p) => p.id));
        const recent = [];
        for (const id of pos.omGetRecentIds()) {
            const product = db.get_product_by_id(id);
            if (seen.has(id) || !canShow(product)) {
                continue;
            }
            seen.add(id);
            recent.push(product);
        }
        return [
            ...favorites.map((product) => ({ product, kind: "favorite" })),
            ...recent.map((product) => ({ product, kind: "recent" })),
        ];
    }
    image(product) {
        return productImageUrl(product);
    }
    add(product) {
        // the same path as a tap on the product card
        this.trigger("click-product", product);
    }
    onKeyDown(product, ev) {
        if (ev.key === "Enter" || ev.key === " ") {
            this.add(product);
        }
    }
}
OmQuickKeys.template = "om_pos_ui.QuickKeys";
Registries.Component.add(OmQuickKeys);

/** Restaurant look: the tables of the floor, next to the products. */
class OmTableRail extends PosComponent {
    setup() {
        super.setup();
        useOrderWatch();
        useShared(rail);
        onMounted(() => posbus.on("table-set", this, () => this.render()));
        onWillUnmount(() => posbus.off("table-set", this));
    }
    get floors() {
        const floors = this.env.pos.floors;
        return floors ? [...floors].sort((a, b) => (a.sequence || 0) - (b.sequence || 0)) : [];
    }
    get floor() {
        const floors = this.floors;
        const table = this.env.pos.table;
        return floors.find((floor) => floor.id === rail.floorId) || (table && table.floor) || floors[0];
    }
    get rail() {
        const pos = this.env.pos;
        const floor = this.floor;
        if (!floor) {
            return false;
        }
        const current = pos.table;
        const tables = (floor.tables || [])
            .filter((table) => table.active !== false)
            .sort((a, b) => (a.name || "").localeCompare(b.name || "", undefined, { numeric: true }))
            .map((table) => ({
                table,
                id: table.id,
                label: table.name,
                current: Boolean(current) && current.id === table.id,
                busy:
                    table.order_count > 0 ||
                    pos.get_table_orders(table).some((order) => !order.finalized && order.get_orderlines().length),
            }));
        return {
            floor,
            many: this.floors.length > 1,
            tables,
            current: current ? current.name : false,
        };
    }
    nextFloor() {
        const floors = this.floors;
        if (floors.length < 2) {
            return;
        }
        const index = floors.indexOf(this.floor);
        rail.floorId = floors[(index + 1) % floors.length].id;
    }
    /**
     * As a tap on the table of the floor plan: the orders of the table left are
     * sent to the server first, as when going back to the floor plan, but the
     * current order stays until the next table has one, so the cart on the screen
     * never shows an empty order.
     */
    pickTable(table) {
        const pos = this.env.pos;
        if (pos.table && pos.table.id === table.id) {
            return;
        }
        pos.sync_from_server(table, pos.get_order_list(), pos.get_order_with_uid());
        pos.set_table(table);
    }
}
OmTableRail.template = "om_pos_ui.TableRail";
Registries.Component.add(OmTableRail);

/** Colours of the Big Touch tiles. */
const TILE_COLORS = [2, 10, 4, 3, 1, 7, 11, 5, 9, 6];

/**
 * The product side of the product screen: categories, favourites and recent
 * products, welcome banner and the table rail of the Restaurant look.
 */
const OmProductsWidget = (ProductsWidget) =>
    class extends ProductsWidget {
        setup() {
            super.setup();
            useShared(omSearch);
            // Enter in the top bar search: one product found is added, none
            // found searches the server, as the search of the point of sale.
            onMounted(() => {
                posbus.on("om-search-enter", this, () => {
                    if (this.omModern) {
                        this.omSearchEnter();
                    }
                });
            });
            onWillUnmount(() => {
                posbus.off("om-search-enter", this);
                // a new visit of the product screen starts without a search
                if (this.omModern) {
                    omSearch.word = "";
                }
            });
        }
        get omModern() {
            return isModernUi(this.env.pos.config);
        }
        get omDash() {
            return isDashUi(this.env.pos.config);
        }
        get omStyle() {
            return uiStyle(this.env.pos.config);
        }
        get searchWord() {
            if (this.omModern) {
                return (omSearch.word || "").trim();
            }
            return super.searchWord;
        }
        _clearSearch() {
            if (this.omModern) {
                omSearch.word = "";
            }
            return super._clearSearch(...arguments);
        }
        async omSearchEnter() {
            const results = this.productsToDisplay;
            if (results.length === 1) {
                this.trigger("click-product", results[0]);
                omSearch.word = "";
                return;
            }
            if (!results.length) {
                await this.omLoadProductsFromServer();
            }
        }
        /** As the database button of the search of the point of sale. */
        async omLoadProductsFromServer() {
            const word = this.searchWord;
            if (!word) {
                return;
            }
            try {
                const productIds = await this.rpc({
                    model: "product.product",
                    method: "search",
                    args: [
                        [
                            "&",
                            ["available_in_pos", "=", true],
                            "|",
                            "|",
                            ["name", "ilike", word],
                            ["default_code", "ilike", word],
                            ["barcode", "ilike", word],
                        ],
                    ],
                    context: this.env.session.user_context,
                });
                if (!productIds.length) {
                    this.showNotification(_.str.sprintf(_t('No product found for "%s".'), word), 3000);
                    return;
                }
                await this.env.pos._addProducts(productIds, false);
                this.render();
            } catch (error) {
                const identified = identifyError(error);
                if (identified instanceof ConnectionLostError || identified instanceof ConnectionAbortedError) {
                    return this.showPopup("OfflineErrorPopup", {
                        title: _t("Network Error"),
                        body: _t(
                            "Product is not loaded. Tried loading the product from the server but there is a network error."
                        ),
                    });
                }
                throw error;
            }
        }
        get omWelcome() {
            const config = this.env.pos.config;
            if (
                this.omStyle !== "dashboard" ||
                !config.om_ui_welcome ||
                this.searchWord ||
                selectedCategoryId(this.env.pos) ||
                this.env.isMobile
            ) {
                return false;
            }
            return {
                title: config.om_ui_welcome_title || _.str.sprintf(_t("Welcome to %s"), config.name),
                subtitle: config.om_ui_welcome_subtitle || _t("Fast. Simple. Powerful."),
            };
        }
        // ------------------------------------------------------------------
        // Categories
        // ------------------------------------------------------------------
        get omHasCategories() {
            return this.env.pos.db.get_category_childs_ids(0).length > 0;
        }
        get omCategories() {
            const db = this.env.pos.db;
            const selectedId = selectedCategoryId(this.env.pos);
            const path = selectedId
                ? [...db.get_category_ancestors_ids(selectedId).filter((id) => id !== db.root_category_id), selectedId]
                : [];
            const result = [];
            const walk = (ids, depth) => {
                for (const id of ids) {
                    const category = db.category_by_id[id];
                    if (!category) {
                        continue;
                    }
                    result.push(this.omCategoryInfo(category, depth, path, selectedId));
                    if (path[depth] === id) {
                        walk(db.get_category_childs_ids(id), depth + 1);
                    }
                }
            };
            walk(db.get_category_childs_ids(db.root_category_id), 0);
            return result;
        }
        omCategoryInfo(category, depth, path, selectedId) {
            const db = this.env.pos.db;
            const icon = category.om_icon || false;
            return {
                id: category.id,
                name: category.name,
                isSelected: path.includes(category.id),
                isChildren: selectedId ? db.get_category_childs_ids(selectedId).includes(category.id) : depth === 0,
                omDepth: Math.min(depth, 3),
                omIcon: icon,
                omImg:
                    !icon && category.om_has_image
                        ? `/web/image?model=pos.category&field=image_128&id=${category.id}&unique=${category.write_date}`
                        : false,
                omTile: TILE_COLORS[(category.sequence || category.id) % TILE_COLORS.length],
            };
        }
        get omBreadcrumb() {
            const db = this.env.pos.db;
            const selectedId = selectedCategoryId(this.env.pos);
            if (!this.omModern || !selectedId) {
                return [];
            }
            const parents = db.get_category_ancestors_ids(selectedId).filter((id) => id !== db.root_category_id);
            if (!parents.length) {
                return [];
            }
            return [...parents, selectedId].map((id) => db.category_by_id[id]).filter(Boolean);
        }
        omSelectCategory(id) {
            setSelectedCategoryId(this.env.pos, id);
        }
        /** Restaurant look: the table rail next to the products. */
        get omShowTableRail() {
            const pos = this.env.pos;
            return (
                this.omStyle === "restaurant" &&
                !this.env.isMobile &&
                Boolean(pos.set_table) &&
                Boolean(pos.config.iface_floorplan)
            );
        }
    };

Registries.Component.extend(ProductsWidget, OmProductsWidget);

/** The looks: the column of the products gets its own class. */
const OmProductList = (ProductList) =>
    class extends ProductList {
        get omModern() {
            return isModernUi(this.env.pos.config);
        }
    };

Registries.Component.extend(ProductList, OmProductList);

export { OmTopSearch, OmCategoryList, OmQuickKeys, OmTableRail, OmProductsWidget, OmProductList };
