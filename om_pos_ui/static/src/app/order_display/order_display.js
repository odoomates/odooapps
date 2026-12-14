import { OrderDisplay } from "@point_of_sale/app/components/order_display/order_display";
import { patch } from "@web/core/utils/patch";
import { isDashUi } from "@om_pos_ui/app/pos_ui_utils";

/** Discount row of the cart totals in the looks built on Touch & Scan. */
patch(OrderDisplay.prototype, {
    /** Discount of the lines, in the tax display of the config (excluded when the subtotal shows). */
    get omDiscountValues() {
        const order = this.order;
        if (this.props.mode === "receipt" || !isDashUi(order?.config_id)) {
            return false;
        }
        let amount = 0;
        const rates = new Set();
        for (const line of order.getOrderlines()) {
            if (!line.discount || line.combo_parent_id) {
                continue;
            }
            amount += (line.displayPriceNoDiscount || 0) - (line.displayPrice || 0);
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
            amount: `- ${this.formatCurrency(values.amount)}`,
            rate: values.rate ? `${Math.round(values.rate * 100) / 100}%` : false,
        };
    },
    /** Subtotal before the discount, so subtotal - discount + taxes = total. */
    get omSubtotal() {
        const values = this.omDiscountValues;
        return values
            ? this.formatCurrency(this.order.priceExcl + values.amount)
            : this.order.currencyDisplayPriceExcl;
    },
});
