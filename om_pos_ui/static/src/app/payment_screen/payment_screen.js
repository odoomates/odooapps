import { PaymentScreen } from "@point_of_sale/app/screens/payment_screen/payment_screen";
import { patch } from "@web/core/utils/patch";
import { formatCurrency } from "@web/core/currency";
import { roundPrecision } from "@web/core/utils/numbers";
import { isModernUi, suggestCashAmounts, uiOption } from "@om_pos_ui/app/pos_ui_utils";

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
        return line && line.payment_method_id?.type === "cash" && !line.payment_method_id.use_payment_terminal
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
        const others = order.payment_ids
            .filter((line) => line !== cashLine && !line.is_change)
            .reduce((sum, line) => sum + line.get_amount(), 0);
        return order.getTotalDue() - others;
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
            const added = await this.addNewPaymentLine(this.omCashMethod);
            if (!added || !this.omSelectedCashLine) {
                return;
            }
        }
        this.numberBuffer.reset();
        this.updateSelectedPaymentline(amount);
    },
    get omSummaryLines() {
        return this.currentOrder.get_orderlines().filter((line) => !line.combo_parent_id);
    },
    get omPaidAmount() {
        return this.currentOrder.payment_ids
            .filter((line) => !line.is_change)
            .reduce((sum, line) => sum + line.get_amount(), 0);
    },
    /**
     * The stock on the product cards is read when the session loads. Lower it on the
     * device after each validated order, so the cards stay close to the truth.
     */
    async afterOrderValidation() {
        const order = this.currentOrder;
        if (order && !order.uiState.omStockApplied) {
            order.uiState.omStockApplied = true;
            for (const line of order.lines) {
                const product = line.product_id;
                if (product?.is_storable && typeof product.qty_available === "number") {
                    product.qty_available -= line.qty;
                }
            }
        }
        return await super.afterOrderValidation(...arguments);
    },
});
