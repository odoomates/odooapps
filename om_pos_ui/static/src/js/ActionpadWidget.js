/** @odoo-module */

import ActionpadWidget from "point_of_sale.ActionpadWidget";
import Registries from "point_of_sale.Registries";
import { currentScreen, isDashUi, isTouchUi, uiStyle, useOrderWatch } from "@om_pos_ui/js/pos_ui_utils";

const OmActionpadWidget = (ActionpadWidget) =>
    class extends ActionpadWidget {
        setup() {
            super.setup();
            // the total on the Pay button follows the order
            useOrderWatch();
        }
        get omOrder() {
            return this.env.pos.get_order();
        }
        get omPayTotal() {
            const order = this.omOrder;
            if (!isTouchUi(this.env.pos.config) || !order || currentScreen() !== "ProductScreen") {
                return "";
            }
            return this.env.pos.format_currency(order.get_total_with_tax());
        }
        /** "Pay" with the total on the product screen of the looks built on Touch & Scan. */
        get omDashPay() {
            return Boolean(this.omPayTotal) && isDashUi(this.env.pos.config);
        }
        get omPayNow() {
            return uiStyle(this.env.pos.config) === "bigtouch";
        }
    };

Registries.Component.extend(ActionpadWidget, OmActionpadWidget);

export default OmActionpadWidget;
