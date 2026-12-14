import OrderPaymentValidation from "@point_of_sale/app/utils/order_payment_validation";
import { patch } from "@web/core/utils/patch";

/**
 * The stock on the product cards is read when the session loads. Lower it on the
 * device after each validated order, so the cards stay close to the truth.
 */
patch(OrderPaymentValidation.prototype, {
    async afterOrderValidation() {
        const order = this.order;
        if (order && !order.uiState.omStockApplied) {
            order.uiState.omStockApplied = true;
            for (const line of order.lines) {
                const template = line.product_id?.product_tmpl_id;
                if (template?.is_storable && typeof template.qty_available === "number") {
                    template.qty_available -= line.qty;
                }
            }
        }
        return await super.afterOrderValidation(...arguments);
    },
});
