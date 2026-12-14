import { PaymentScreenStatus } from "@point_of_sale/app/screens/payment_screen/payment_status/payment_status";
import { patch } from "@web/core/utils/patch";
import { isModernUi } from "@om_pos_ui/app/pos_ui_utils";

/**
 * The stock status shows the change with a minus sign. Under the "Change" label
 * the cashier hands that amount back, so it is shown without the sign.
 */
patch(PaymentScreenStatus.prototype, {
    get changeText() {
        const order = this.props.order;
        if (isModernUi(order.config) && order.get_change() > 0) {
            return this.env.utils.formatCurrency(order.get_change());
        }
        return super.changeText;
    },
});
