/** @odoo-module */

import PosComponent from "point_of_sale.PosComponent";
import ProductScreen from "point_of_sale.ProductScreen";
import Registries from "point_of_sale.Registries";
import core from "web.core";
import { posbus } from "point_of_sale.utils";
import { isDashUi, uiStyle, useOrderWatch } from "@om_pos_ui/js/pos_ui_utils";

const _t = core._t;

/**
 * Action tiles of the looks built on Touch & Scan. The stock buttons stay; these
 * only add the shortcuts of the looks, as buttons of the product screen.
 */
class OmOrdersButton extends PosComponent {
    onClick() {
        this.showScreen("TicketScreen");
    }
}
OmOrdersButton.template = "om_pos_ui.OrdersButton";
Registries.Component.add(OmOrdersButton);

ProductScreen.addControlButton({
    component: OmOrdersButton,
    condition: function () {
        return isDashUi(this.env.pos.config) && ["clean", "elegant"].includes(uiStyle(this.env.pos.config));
    },
});

/** Looks built on Touch & Scan: the customer of the order as an action tile. */
class OmCustomerButton extends PosComponent {
    setup() {
        super.setup();
        useOrderWatch();
    }
    get partner() {
        const order = this.env.pos.get_order();
        return order ? order.get_client() : null;
    }
    onClick() {
        // the customer list of the product screen, also from the More popup
        posbus.trigger("om-select-customer");
    }
}
OmCustomerButton.template = "om_pos_ui.CustomerButton";
Registries.Component.add(OmCustomerButton);

ProductScreen.addControlButton({
    component: OmCustomerButton,
    condition: function () {
        return isDashUi(this.env.pos.config);
    },
});

class OmDiscountButton extends PosComponent {
    get order() {
        return this.env.pos.get_order();
    }
    omDiscountLines() {
        return (this.order ? this.order.get_orderlines() : []).filter(
            (line) => !line.refunded_orderline_id && !line.isTipLine() && line.get_quantity() > 0
        );
    }
    /** Same discount on every line of the order, as the % key of the keypad does per line. */
    async onClick() {
        const order = this.order;
        if (!order || order.finalized) {
            return;
        }
        const lines = this.omDiscountLines();
        if (!lines.length) {
            await this.showPopup("ErrorPopup", {
                title: _t("Discount"),
                body: _t("Add products to the order first."),
            });
            return;
        }
        const rates = new Set(lines.map((line) => line.get_discount() || 0));
        const { confirmed, payload } = await this.showPopup("NumberPopup", {
            title: _t("Discount on the order (%)"),
            startingValue: rates.size === 1 ? [...rates][0] || 0 : 0,
            isInputSelected: true,
        });
        if (!confirmed || payload === undefined || payload === null || payload === "") {
            return;
        }
        const discount = parseFloat(payload);
        if (isNaN(discount) || discount < 0 || discount > 100) {
            return;
        }
        for (const line of lines) {
            line.set_discount(discount);
        }
    }
}
OmDiscountButton.template = "om_pos_ui.DiscountButton";
Registries.Component.add(OmDiscountButton);

ProductScreen.addControlButton({
    component: OmDiscountButton,
    condition: function () {
        // As the % key of the keypad: manual discounts on.
        return isDashUi(this.env.pos.config) && Boolean(this.env.pos.config.manual_discount);
    },
});

/** Looks built on Touch & Scan: the buttons that do not fit under the cart. */
class OmMoreButton extends PosComponent {
    onClick() {
        posbus.trigger("om-show-more");
    }
}
OmMoreButton.template = "om_pos_ui.MoreButton";
Registries.Component.add(OmMoreButton);

ProductScreen.addControlButton({
    component: OmMoreButton,
    condition: function () {
        return isDashUi(this.env.pos.config);
    },
});

export { OmOrdersButton, OmCustomerButton, OmDiscountButton, OmMoreButton };
