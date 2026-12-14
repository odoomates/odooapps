/** @odoo-module */

import OrderSummary from "point_of_sale.OrderSummary";
import Registries from "point_of_sale.Registries";
import { isDashUi, isModernUi } from "@om_pos_ui/js/pos_ui_utils";

/** Totals of the cart in the looks: taxes and total on their own rows, with the discount of the lines. */
const OmOrderSummary = (OrderSummary) =>
    class extends OrderSummary {
        get omModern() {
            return isModernUi(this.env.pos.config);
        }
        /** Discount of the lines, in the tax display of the config. */
        get omDiscountValues() {
            const order = this.props.order;
            if (!order || !isDashUi(this.env.pos.config)) {
                return false;
            }
            const included = this.env.pos.config.iface_tax_included === "total";
            let amount = 0;
            const rates = new Set();
            for (const line of order.get_orderlines()) {
                if (!line.discount) {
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
        }
        get omDiscount() {
            const values = this.omDiscountValues;
            if (!values) {
                return false;
            }
            return {
                amount: `- ${this.env.pos.format_currency(values.amount)}`,
                rate: values.rate ? `${Math.round(values.rate * 100) / 100}%` : false,
            };
        }
    };

Registries.Component.extend(OrderSummary, OmOrderSummary);

export default OmOrderSummary;
