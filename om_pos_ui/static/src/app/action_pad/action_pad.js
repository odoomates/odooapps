import { ActionpadWidget } from "@point_of_sale/app/screens/product_screen/action_pad/action_pad";
import { patch } from "@web/core/utils/patch";
import { isDashUi, isTouchUi, uiStyle } from "@om_pos_ui/app/pos_ui_utils";

patch(ActionpadWidget.prototype, {
    get omPayTotal() {
        const order = this.currentOrder;
        if (!isTouchUi(this.pos.config) || !order || this.pos.router.currentScreen() !== "ProductScreen") {
            return "";
        }
        return order.currencyDisplayPrice || "";
    },
    /** "Pay" with the total on the product screen of the looks built on Touch & Scan. */
    get omDashPay() {
        return Boolean(this.omPayTotal) && isDashUi(this.pos.config);
    },
    /** Restaurant look: Hold beside the restaurant Payment button, which shows the total. */
    get omRestaurant() {
        return (
            uiStyle(this.pos.config) === "restaurant" &&
            this.pos.router.currentScreen() === "ProductScreen" &&
            !this.pos.isSmallProductScreen &&
            Boolean(this.currentOrder)
        );
    },
    get omRestaurantStyle() {
        if (!this.omRestaurant || !this.currentOrder) {
            return "";
        }
        return `--om-total: ${JSON.stringify(` ${this.currentOrder.currencyDisplayPrice || ""}`)};`;
    },
    get omPayNow() {
        return uiStyle(this.pos.config) === "bigtouch";
    },
});
