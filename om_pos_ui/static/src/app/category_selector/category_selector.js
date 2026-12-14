/** @odoo-module */

import { CategorySelector } from "@point_of_sale/app/generic_components/category_selector/category_selector";
import { ProductsWidget } from "@point_of_sale/app/screens/product_screen/product_list/product_list";
import { usePos } from "@point_of_sale/app/store/pos_hook";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { useState } from "@odoo/owl";
import { isDashUi, isModernUi, uiStyle } from "@om_pos_ui/app/pos_ui_utils";
import { omProductScreen } from "@om_pos_ui/app/product_screen/product_screen";

/** Colours of the Big Touch tiles. */
const TILE_COLORS = [2, 10, 4, 3, 1, 7, 11, 5, 9, 6];

// The looks pass these with each category.
Object.assign(CategorySelector.props.categories.shape, {
    isSelected: { type: Boolean, optional: true },
    isChildren: { type: Boolean, optional: true },
    omDepth: { type: Number, optional: true },
    omIcon: { type: [String, Boolean], optional: true },
    omImg: { type: [String, Boolean], optional: true },
    omTile: { type: Number, optional: true },
});

patch(ProductsWidget.prototype, {
    /**
     * The looks list the top categories, with the children of the selected one
     * under it (as the category list of later Odoo versions), instead of the
     * path to the selected category.
     */
    getCategories() {
        if (!isModernUi(this.pos.config)) {
            return super.getCategories(...arguments);
        }
        const db = this.pos.db;
        const selectedId = this.pos.selectedCategoryId || 0;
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
    },
    omCategoryInfo(category, depth, path, selectedId) {
        const db = this.pos.db;
        const icon = category.om_icon || false;
        return {
            id: category.id,
            name: category.name,
            isSelected: path.includes(category.id),
            isChildren: selectedId
                ? db.get_category_childs_ids(selectedId).includes(category.id)
                : depth === 0,
            omDepth: Math.min(depth, 3),
            omIcon: icon,
            omImg:
                !icon && category.has_image
                    ? `/web/image?model=pos.category&field=image_128&id=${category.id}&unique=${category.write_date}`
                    : false,
            omTile: TILE_COLORS[(category.sequence || category.id) % TILE_COLORS.length],
        };
    },
});

patch(CategorySelector.prototype, {
    setup() {
        super.setup(...arguments);
        this.pos = usePos();
        this.ui = useState(useService("ui"));
    },
    get omModern() {
        return isModernUi(this.pos.config);
    },
    get omDash() {
        return isDashUi(this.pos.config);
    },
    get omStyle() {
        return uiStyle(this.pos.config);
    },
    get omAllSelected() {
        return !this.pos.selectedCategoryId;
    },
    omShowImage(category) {
        return Boolean(category.omImg) && !this.omDash && !this.ui.isSmall;
    },
    /** Greeting card and shortcut tiles under the categories of the sidebar looks. */
    get omSidebarExtras() {
        return this.omDash && ["dashboard", "clean", "elegant"].includes(this.omStyle);
    },
    get omShowGreeting() {
        return this.omSidebarExtras && this.pos.config.om_ui_welcome;
    },
    get omCompanyName() {
        return this.pos.company?.name || this.pos.config.name;
    },
    omOpenOrders() {
        this.pos.showScreen("TicketScreen");
    },
    omSelectCustomer() {
        this.pos.selectPartner();
    },
    omMore() {
        omProductScreen.current?.omShowMore();
    },
});
