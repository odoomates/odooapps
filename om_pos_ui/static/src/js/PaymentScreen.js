/** @odoo-module */

import NumberBuffer from "point_of_sale.NumberBuffer";
import PaymentScreen from "point_of_sale.PaymentScreen";
import Registries from "point_of_sale.Registries";
import field_utils from "web.field_utils";
import { round_precision } from "web.utils";
import { formatQty, isModernUi, isStorable, suggestCashAmounts, uiOption } from "@om_pos_ui/js/pos_ui_utils";

/** Cash payment methods without a payment terminal. */
function isCashMethod(method) {
    return Boolean(method && method.is_cash_count && !method.use_payment_terminal);
}

const OmPaymentScreen = (PaymentScreen) =>
    class extends PaymentScreen {
        get omModern() {
            return isModernUi(this.env.pos.config);
        }
        get omCashMethod() {
            return this.payment_methods_from_config.find((pm) => isCashMethod(pm));
        }
        /**
         * The cash line the notes would change: the selected line when it is a cash
         * line, otherwise none (a new cash line is added).
         */
        get omSelectedCashLine() {
            const line = this.selectedPaymentLine;
            return line && isCashMethod(line.payment_method) ? line : null;
        }
        /**
         * What is left to pay without the selected cash line: the notes stay the same
         * while the cashier switches between them.
         */
        get omCashBase() {
            const order = this.currentOrder;
            const cashLine = this.omSelectedCashLine;
            const others = order
                .get_paymentlines()
                .filter((line) => line !== cashLine && !line.is_change)
                .reduce((sum, line) => sum + line.get_amount(), 0);
            return order.get_total_with_tax() + order.get_rounding_applied() - others;
        }
        get omCashNotes() {
            const order = this.currentOrder;
            if (
                !uiOption(this.env.pos.config, "om_ui_cash_notes") ||
                !order ||
                order.finalized ||
                order.getHasRefundLines?.() ||
                !this.omCashMethod
            ) {
                return [];
            }
            const base = this.omCashBase;
            if (!(base > 0)) {
                return [];
            }
            const currency = this.env.pos.currency;
            const exact = round_precision(base, currency.rounding);
            const amounts = suggestCashAmounts(exact, currency.name).filter((a) => a > exact);
            return [
                { amount: exact, label: this.env.pos.format_currency(exact), exact: true },
                ...amounts.map((amount) => ({
                    amount,
                    // whole notes without the decimals
                    label: Number.isInteger(amount) ? this.omFormatWhole(amount) : this.env.pos.format_currency(amount),
                    exact: false,
                })),
            ];
        }
        /** A whole amount with the currency symbol and without decimals. */
        omFormatWhole(amount) {
            const currency = this.env.pos.currency;
            const value = field_utils.format.float(amount, { digits: [69, 0] });
            return currency.position === "after"
                ? `${value} ${currency.symbol || ""}`
                : `${currency.symbol || ""} ${value}`;
        }
        omPayCash(amount) {
            if (!this.omSelectedCashLine) {
                const added = this.addNewPaymentLine({ detail: this.omCashMethod });
                if (!added || !this.omSelectedCashLine) {
                    return;
                }
            }
            NumberBuffer.reset();
            this.omSelectedCashLine.set_amount(amount);
        }
        get omSummaryLines() {
            return this.currentOrder.get_orderlines();
        }
        omLineQty(line) {
            return formatQty(this.env.pos, line.get_quantity());
        }
        get omTotalDue() {
            const order = this.currentOrder;
            return order.get_total_with_tax() + order.get_rounding_applied();
        }
        get omTotalTax() {
            const order = this.currentOrder;
            const tax = order.get_total_tax();
            return Math.abs(tax) >= this.env.pos.currency.rounding / 2 ? tax : 0;
        }
        get omPaidAmount() {
            return this.currentOrder
                .get_paymentlines()
                .filter((line) => !line.is_change)
                .reduce((sum, line) => sum + line.get_amount(), 0);
        }
        /**
         * The stock on the product cards is read when the session loads. Lower it on the
         * device after each validated order, so the cards stay close to the truth. The
         * order also counts in the sales of the status bar.
         */
        async _finalizeValidation() {
            const order = this.currentOrder;
            if (order && !order.omValidationCounted) {
                order.omValidationCounted = true;
                if (isModernUi(this.env.pos.config)) {
                    this.env.pos.omCountValidatedOrder(order);
                }
                for (const line of order.get_orderlines()) {
                    const product = line.get_product();
                    if (isStorable(product) && typeof product.qty_available === "number") {
                        product.qty_available -= line.get_quantity();
                    }
                }
            }
            return await super._finalizeValidation(...arguments);
        }
    };

Registries.Component.extend(PaymentScreen, OmPaymentScreen);

export default OmPaymentScreen;
