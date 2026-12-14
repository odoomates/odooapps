/** @odoo-module */

import { Component } from "@odoo/owl";
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { NumberPopup } from "@point_of_sale/app/utils/input_popups/number_popup";
import { ErrorPopup } from "@point_of_sale/app/errors/popups/error_popup";
import { usePos } from "@point_of_sale/app/store/pos_hook";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { isDashUi, uiStyle } from "@om_pos_ui/app/pos_ui_utils";
import { omProductScreen } from "@om_pos_ui/app/product_screen/product_screen";

/**
 * Action tiles of the looks built on Touch & Scan. The stock buttons stay; these
 * only add the shortcuts of the looks, as buttons of the product screen.
 */
export class OmOrdersButton extends Component {
    static template = "om_pos_ui.OrdersButton";

    setup() {
        this.pos = usePos();
    }
    onClick() {
        this.pos.showScreen("TicketScreen");
    }
}

ProductScreen.addControlButton({
    component: OmOrdersButton,
    condition: function () {
        return isDashUi(this.pos.config) && ["clean", "elegant"].includes(uiStyle(this.pos.config));
    },
});

/** Looks built on Touch & Scan: the customer of the order as an action tile. */
export class OmCustomerButton extends Component {
    static template = "om_pos_ui.CustomerButton";

    setup() {
        this.pos = usePos();
    }
    get partner() {
        return this.pos.get_order()?.get_partner();
    }
    onClick() {
        this.pos.selectPartner();
    }
}

ProductScreen.addControlButton({
    component: OmCustomerButton,
    condition: function () {
        // The restaurant has its own customer button.
        return isDashUi(this.pos.config) && !this.pos.config.module_pos_restaurant;
    },
});

export class OmDiscountButton extends Component {
    static template = "om_pos_ui.DiscountButton";

    setup() {
        this.pos = usePos();
        this.popup = useService("popup");
    }
    get order() {
        return this.pos.get_order();
    }
    omDiscountLines() {
        return (this.order?.get_orderlines() || []).filter(
            (line) =>
                !line.comboParent && !line.refunded_orderline_id && !line.isTipLine() && line.get_quantity() > 0
        );
    }
    /** Same discount on every line of the order, as the % key of the keypad does per line. */
    async onClick() {
        const order = this.order;
        if (!order || order.finalized || order._isRefundOrder()) {
            return;
        }
        const lines = this.omDiscountLines();
        if (!lines.length) {
            await this.popup.add(ErrorPopup, {
                title: _t("Discount"),
                body: _t("Add products to the order first."),
            });
            return;
        }
        const rates = new Set(lines.map((line) => line.get_discount() || 0));
        const { confirmed, payload } = await this.popup.add(NumberPopup, {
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
            await this.pos.setDiscountFromUI(line, discount);
        }
    }
}

ProductScreen.addControlButton({
    component: OmDiscountButton,
    condition: function () {
        // As the % key of the keypad: manual discounts on.
        return isDashUi(this.pos.config) && Boolean(this.pos.config.manual_discount);
    },
});

/** Looks built on Touch & Scan: the buttons that do not fit under the cart. */
export class OmMoreButton extends Component {
    static template = "om_pos_ui.MoreButton";

    onClick() {
        return omProductScreen.current?.omShowMore();
    }
}

ProductScreen.addControlButton({
    component: OmMoreButton,
    condition: function () {
        return isDashUi(this.pos.config);
    },
});
