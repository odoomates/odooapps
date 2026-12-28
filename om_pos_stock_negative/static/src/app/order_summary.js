import { patch } from "@web/core/utils/patch";
import { OrderSummary } from "@point_of_sale/app/screens/product_screen/order_summary/order_summary";

patch(OrderSummary.prototype, {
    _setValue(val) {
        const order = this.currentOrder;
        const selected = order?.get_selected_orderline();
        const line = selected?.combo_parent_id || selected;
        const formerQuantity = line?.get_quantity();
        const result = super._setValue(...arguments);
        if (
            line &&
            val !== "remove" &&
            order.lines.includes(line) &&
            line.get_quantity() > Math.max(formerQuantity, 0)
        ) {
            this.pos.omCheckQuantity(order, line, formerQuantity);
        }
        return result;
    },
});
