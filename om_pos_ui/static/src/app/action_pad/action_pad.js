/** @odoo-module */

import { ActionpadWidget } from "@point_of_sale/app/screens/product_screen/action_pad/action_pad";
import { patch } from "@web/core/utils/patch";
import { currentScreen, isDashUi, isTouchUi, uiStyle } from "@om_pos_ui/app/pos_ui_utils";

patch(ActionpadWidget.prototype, {
    get omOrder() {
        return this.pos.get_order();
    },
    get omPayTotal() {
        const order = this.omOrder;
        if (
            !isTouchUi(this.pos.config) ||
            !order ||
            this.props.actionType !== "payment" ||
            currentScreen(this.pos) !== "ProductScreen"
        ) {
            return "";
        }
        return this.env.utils.formatCurrency(order.get_total_with_tax());
    },
    /** "Pay" with the total on the product screen of the looks built on Touch & Scan. */
    get omDashPay() {
        return Boolean(this.omPayTotal) && isDashUi(this.pos.config);
    },
    /** Restaurant look: the restaurant Payment button shows the total. */
    get omRestaurantStyle() {
        const order = this.omOrder;
        if (
            uiStyle(this.pos.config) !== "restaurant" ||
            currentScreen(this.pos) !== "ProductScreen" ||
            this.ui.isSmall ||
            !order
        ) {
            return "";
        }
        const total = this.env.utils.formatCurrency(order.get_total_with_tax());
        return `--om-total: ${JSON.stringify(` ${total}`)};`;
    },
    get omPayNow() {
        return uiStyle(this.pos.config) === "bigtouch";
    },
});
