/** @odoo-module */

import { PaymentScreen } from "@point_of_sale/app/screens/payment_screen/payment_screen";
import { patch } from "@web/core/utils/patch";
import { formatCurrency } from "@web/core/currency";
import { roundPrecision } from "@web/core/utils/numbers";
import { isModernUi, isStorable, suggestCashAmounts, uiOption } from "@om_pos_ui/app/pos_ui_utils";

patch(PaymentScreen.prototype, {
    get omModern() {
        return isModernUi(this.pos.config);
    },
    get omCashMethod() {
        return this.payment_methods_from_config.find(
            (pm) => pm.type === "cash" && !pm.use_payment_terminal
        );
    },
    /**
     * The cash line the notes would change: the selected line when it is a cash
     * line, otherwise none (a new cash line is added).
     */
    get omSelectedCashLine() {
        const line = this.selectedPaymentLine;
        return line && line.payment_method?.type === "cash" && !line.payment_method.use_payment_terminal
            ? line
            : null;
    },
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
    },
    get omCashNotes() {
        if (
            !uiOption(this.pos.config, "om_ui_cash_notes") ||
            this.currentOrder._isRefundOrder() ||
            !this.omCashMethod ||
            this.currentOrder.finalized
        ) {
            return [];
        }
        const base = this.omCashBase;
        if (!(base > 0)) {
            return [];
        }
        const currency = this.pos.currency;
        const exact = roundPrecision(base, currency.rounding);
        const amounts = suggestCashAmounts(exact, currency.name).filter((a) => a > exact);
        return [
            { amount: exact, label: this.env.utils.formatCurrency(exact), exact: true },
            ...amounts.map((amount) => ({
                amount,
                // whole notes without the decimals
                label: formatCurrency(amount, currency.id, Number.isInteger(amount) ? { digits: [69, 0] } : {}),
                exact: false,
            })),
        ];
    },
    async omPayCash(amount) {
        if (!this.omSelectedCashLine) {
            const added = this.addNewPaymentLine(this.omCashMethod);
            if (!added || !this.omSelectedCashLine) {
                return;
            }
        }
        this.numberBuffer.reset();
        this.updateSelectedPaymentline(amount);
    },
    get omSummaryLines() {
        return this.currentOrder.get_orderlines().filter((line) => !line.comboParent);
    },
    get omTotalDue() {
        const order = this.currentOrder;
        return order.get_total_with_tax() + order.get_rounding_applied();
    },
    get omPaidAmount() {
        return this.currentOrder
            .get_paymentlines()
            .filter((line) => !line.is_change)
            .reduce((sum, line) => sum + line.get_amount(), 0);
    },
    /**
     * The stock on the product cards is read when the session loads. Lower it on the
     * device after each validated order, so the cards stay close to the truth. The
     * order also counts in the sales of the status bar.
     */
    async afterOrderValidation() {
        const order = this.currentOrder;
        if (order && !order.omValidationCounted) {
            order.omValidationCounted = true;
            if (isModernUi(this.pos.config)) {
                this.pos.omCountValidatedOrder(order);
            }
            for (const line of order.get_orderlines()) {
                const product = line.get_product();
                if (isStorable(product) && typeof product.qty_available === "number") {
                    product.qty_available -= line.get_quantity();
                }
            }
        }
        return await super.afterOrderValidation(...arguments);
    },
});
