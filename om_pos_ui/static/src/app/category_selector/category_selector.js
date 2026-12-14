import { CategorySelector } from "@point_of_sale/app/generic_components/category_selector/category_selector";
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { usePos } from "@point_of_sale/app/store/pos_hook";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { ControlButtonsPopup } from "@point_of_sale/app/screens/product_screen/control_buttons/control_buttons";
import { isDashUi, isModernUi, uiStyle } from "@om_pos_ui/app/pos_ui_utils";

/** Colours of the Big Touch tiles for categories without a colour. */
const TILE_COLORS = [2, 10, 4, 3, 1, 7, 11, 5, 9, 6];

// The product screen passes these with each category.
Object.assign(CategorySelector.props.categories.shape, {
    omDepth: { type: Number, optional: true },
    omIcon: { type: [String, Boolean], optional: true },
    omImg: { type: [String, Boolean], optional: true },
    omTile: { type: Number, optional: true },
});

patch(ProductScreen.prototype, {
    getChildCategoriesInfo(category) {
        const info = super.getChildCategoriesInfo(...arguments);
        info.omDepth = Math.min(category.allParents?.length || 0, 3);
        info.omIcon = category.om_icon || false;
        info.omImg =
            !info.omIcon && category.has_image
                ? `/web/image?model=pos.category&field=image_128&id=${category.id}`
                : false;
        info.omTile = category.color || TILE_COLORS[(category.sequence || category.id) % TILE_COLORS.length];
        return info;
    },
});

patch(CategorySelector.prototype, {
    setup() {
        super.setup(...arguments);
        this.pos = usePos();
        this.omDialog = useService("dialog");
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
        return !this.pos.selectedCategory?.id;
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
        this.omDialog.add(ControlButtonsPopup);
    },
});
