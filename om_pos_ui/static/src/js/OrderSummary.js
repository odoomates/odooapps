/** @odoo-module */

import OrderSummary from "point_of_sale.OrderSummary";
import Registries from "point_of_sale.Registries";
import { float_is_zero } from "web.utils";
import { isDashUi, isModernUi } from "@om_pos_ui/js/pos_ui_utils";

/** Totals of the cart in the looks: taxes and total on their own rows, with the discount of the lines. */
const OmOrderSummary = (OrderSummary) =>
    class extends OrderSummary {
        get omModern() {
            return isModernUi(this.env.pos.config);
        }
        get omOrder() {
            return this.env.pos.get_order();
        }
        getTotal() {
            return this.env.pos.format_currency(this.omOrder.get_total_with_tax());
        }
        getTax() {
            const order = this.omOrder;
            const taxAmount = order.get_total_with_tax() - order.get_total_without_tax();
            return {
                hasTax: !float_is_zero(taxAmount, this.env.pos.currency.decimals),
                displayAmount: this.env.pos.format_currency(taxAmount),
            };
        }
        /** Discount of the lines, in the tax display of the config. */
        get omDiscountValues() {
            const order = this.omOrder;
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
