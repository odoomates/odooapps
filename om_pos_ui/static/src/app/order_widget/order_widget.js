/** @odoo-module */

import { OrderWidget } from "@point_of_sale/app/generic_components/order_widget/order_widget";
import { patch } from "@web/core/utils/patch";
import { isDashUi } from "@om_pos_ui/app/pos_ui_utils";

// The cart of the product screen passes its order in the looks: totals and discount row.
OrderWidget.props = { ...OrderWidget.props, omOrder: { type: Object, optional: true } };

/** Discount row of the cart totals in the looks built on Touch & Scan. */
patch(OrderWidget.prototype, {
    /** Discount of the lines, in the tax display of the config. */
    get omDiscountValues() {
        const order = this.props.omOrder;
        if (!order || !isDashUi(order.pos.config)) {
            return false;
        }
        const included = order.pos.config.iface_tax_included === "total";
        let amount = 0;
        const rates = new Set();
        for (const line of order.get_orderlines()) {
            if (!line.discount || line.comboParent) {
                continue;
            }
            const prices = line.get_all_prices();
            amount += included
                ? prices.priceWithTaxBeforeDiscount - prices.priceWithTax
                : prices.priceWithoutTaxBeforeDiscount - prices.priceWithoutTax;
            rates.add(line.discount);
        }
        if (!(amount > 0)) {
            return false;
        }
        return { amount, rate: rates.size === 1 ? [...rates][0] : false };
    },
    get omDiscount() {
        const values = this.omDiscountValues;
        if (!values) {
            return false;
        }
        return {
            amount: `- ${this.env.utils.formatCurrency(values.amount)}`,
            rate: values.rate ? `${Math.round(values.rate * 100) / 100}%` : false,
        };
    },
});
