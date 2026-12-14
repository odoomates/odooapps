import { PaymentScreenStatus } from "@point_of_sale/app/screens/payment_screen/payment_status/payment_status";
import { patch } from "@web/core/utils/patch";
import { isModernUi } from "@om_pos_ui/app/pos_ui_utils";

/**
 * The order keeps the change as a negative amount. Under the "Change" label the
 * cashier hands that amount back, so it is shown without the minus sign.
 */
patch(PaymentScreenStatus.prototype, {
    get amountText() {
        const order = this.order;
        if (isModernUi(order.config_id) && !this.isRemaining && order.change < 0) {
            return this.env.utils.formatCurrency(Math.abs(order.change));
        }
        return super.amountText;
    },
});
