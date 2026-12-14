/** @odoo-module */

import PosComponent from "point_of_sale.PosComponent";
import ProductsWidget from "point_of_sale.ProductsWidget";
import Registries from "point_of_sale.Registries";
import core from "web.core";
import {
    isDashUi,
    isFavorite,
    isModernUi,
    isTouchUi,
    productImageUrl,
    uiOption,
    uiStyle,
} from "@om_pos_ui/js/pos_ui_utils";

const _t = core._t;
const { onMounted, onWillUnmount, reactive, useEffect, useRef, useState } = owl;

const FAVORITE_LIMIT = 8;

/** The product search of the top bar, read by the product list. */
export const omSearch = reactive({ word: "" });

/** Restaurant look: floor shown in the table rail, when the cashier picks another one. */
const rail = reactive({ floorId: false });

/**
 * Product search of the top bar of the looks. It keeps the word in `omSearch`;
 * the product list reads it as the search of its own control panel.
 */
class OmTopSearch extends PosComponent {
    setup() {
        super.setup();
        this.search = useState(omSearch);
        this.inputRef = useRef("input");
        let timer = null;
        this.onInput = (ev) => {
            clearTimeout(timer);
            const value = ev.target.value;
            timer = setTimeout(() => {
                omSearch.word = value;
            }, 250);
        };
        // The "search" link of the product information popup.
        onMounted(() => {
            this.env.posbus.on("search-product-from-info-popup", this, (name) => {
                this.env.pos.setSelectedCategoryId(0);
                omSearch.word = name;
            });
        });
        onWillUnmount(() => {
            clearTimeout(timer);
            this.env.posbus.off("search-product-from-info-popup", this);
        });
        useEffect(
            (word) => {
                const input = this.inputRef.el;
                if (input && input.value !== word) {
                    input.value = word;
                }
            },
            () => [this.search.word]
        );
    }
    onKeyUp(ev) {
        if (ev.key === "Enter" && ev.target.value) {
            omSearch.word = ev.target.value;
            this.env.posbus.trigger("om-search-more");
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
        return !this.env.pos.selectedCategoryId;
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
        return this.env.pos.company?.name || this.env.pos.config.name;
    }
    select(id) {
        this.env.pos.setSelectedCategoryId(id);
    }
    omOpenOrders() {
        this.showScreen("TicketScreen");
    }
    omSelectCustomer() {
        this.env.posbus.trigger("om-select-customer");
    }
    omMore() {
        this.env.posbus.trigger("om-show-more");
    }
}
OmCategoryList.template = "om_pos_ui.CategoryList";
Registries.Component.add(OmCategoryList);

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
            this.omRailState = useState(rail);
            this.omSearchState = useState(omSearch);
            // "Search more" of the top bar search (Enter key).
            onMounted(() => {
                this.env.posbus.on("om-search-more", this, () => {
                    if (this.omModern) {
                        this.state.searchWord = omSearch.word;
                        this._onPressEnterKey();
                    }
                });
            });
            onWillUnmount(() => {
                this.env.posbus.off("om-search-more", this);
                // a new visit of the product screen starts without a search
                if (this.omModern) {
                    omSearch.word = "";
                }
            });
            // The search of the top bar is the search word of the list, so that
            // "Search more" loads the products of the server as the stock search does.
            useEffect(
                (word) => {
                    if (this.omModern) {
                        this.state.searchWord = word;
                    }
                },
                () => [this.omSearchState.word]
            );
        }
        get omModern() {
            return isModernUi(this.env.pos.config);
        }
        get omTouch() {
            return isTouchUi(this.env.pos.config);
        }
        get omDash() {
            return isDashUi(this.env.pos.config);
        }
        get omStyle() {
            return uiStyle(this.env.pos.config);
        }
        get searchWord() {
            if (this.omModern) {
                return (this.omSearchState.word || "").trim();
            }
            return super.searchWord;
        }
        get omWelcome() {
            const config = this.env.pos.config;
            if (
                this.omStyle !== "dashboard" ||
                !config.om_ui_welcome ||
                this.searchWord ||
                this.env.pos.selectedCategoryId ||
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
            const selectedId = this.env.pos.selectedCategoryId || 0;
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
                    !icon && category.has_image
                        ? `/web/image?model=pos.category&field=image_128&id=${category.id}&unique=${category.write_date}`
                        : false,
                omTile: TILE_COLORS[(category.sequence || category.id) % TILE_COLORS.length],
            };
        }
        get omBreadcrumb() {
            const db = this.env.pos.db;
            const selectedId = this.env.pos.selectedCategoryId;
            if (!this.omModern || !selectedId) {
                return [];
            }
            const parents = db.get_category_ancestors_ids(selectedId).filter((id) => id !== db.root_category_id);
            if (!parents.length) {
                return [];
            }
            return [...parents, selectedId].map((id) => db.category_by_id[id]).filter(Boolean);
        }
        // ------------------------------------------------------------------
        // Restaurant table rail
        // ------------------------------------------------------------------
        get omFloors() {
            const floors = this.env.pos.floors;
            return floors ? [...floors].sort((a, b) => (a.sequence || 0) - (b.sequence || 0)) : [];
        }
        get omFloor() {
            const floors = this.omFloors;
            return (
                floors.find((floor) => floor.id === this.omRailState.floorId) ||
                this.env.pos.table?.floor ||
                floors[0]
            );
        }
        /** Restaurant look: the tables of the floor, next to the products. */
        get omTableRail() {
            const pos = this.env.pos;
            if (this.omStyle !== "restaurant" || this.env.isMobile || !pos.setTable || !pos.config.iface_floorplan) {
                return false;
            }
            const floor = this.omFloor;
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
                    current: current?.id === table.id,
                    busy:
                        table.order_count > 0 ||
                        pos.getTableOrders(table.id).some((order) => !order.finalized && order.get_orderlines().length),
                }));
            return {
                floor,
                many: this.omFloors.length > 1,
                tables,
                current: current ? current.name : false,
            };
        }
        omNextFloor() {
            const floors = this.omFloors;
            if (floors.length < 2) {
                return;
            }
            const index = floors.indexOf(this.omFloor);
            this.omRailState.floorId = floors[(index + 1) % floors.length].id;
        }
        /** As a tap on the table of the floor plan: the orders of the table are synced first. */
        async omPickTable(table) {
            const pos = this.env.pos;
            if (pos.table?.id === table.id) {
                return;
            }
            // As unsetTable, but the current order stays until the next table has one:
            // the cart on the screen never shows an empty order.
            pos._syncTableOrdersToServer();
            await pos.setTable(table);
            const order = pos.get_order();
            this.showScreen(order?.get_screen_data().name || "ProductScreen");
        }
        // ------------------------------------------------------------------
        // Favourites and recent products
        // ------------------------------------------------------------------
        /**
         * Favourite products first, then the products last added on this device.
         * Shown when no search is typed, so it never hides a search result.
         */
        get omQuickKeys() {
            const pos = this.env.pos;
            if (!uiOption(pos.config, "om_ui_quick_keys") || this.searchWord) {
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
        omQuickKeyImage(product) {
            return productImageUrl(product);
        }
        omAddProduct(product) {
            // the same path as a tap on the product card
            this.trigger("click-product", product);
        }
    };

Registries.Component.extend(ProductsWidget, OmProductsWidget);

export { OmTopSearch, OmCategoryList, OmProductsWidget };
