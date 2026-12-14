import { onWillRender } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { OrderReceipt } from "@point_of_sale/app/screens/receipt_screen/receipt/order_receipt";
import { ReceiptHeader } from "@point_of_sale/app/screens/receipt_screen/receipt/receipt_header/receipt_header";
import { OrderWidget } from "@point_of_sale/app/generic_components/order_widget/order_widget";
import { Orderline } from "@point_of_sale/app/generic_components/orderline/orderline";
import { omReceiptLine, omReceiptValues } from "@om_pos_receipt_designer/receipt/receipt_values";

/**
 * Receipt designer on top of the standard receipt components: the receipt reads the layout values
 * (`omr`) of the order's point of sale from its printed data; without a layout `omr` is false and
 * the receipt is the standard one. The header and the lines get the same values through an `omr` prop.
 */
const OMR_PROP = { omr: { type: [Object, Boolean], optional: true } };
ReceiptHeader.props = { ...ReceiptHeader.props, ...OMR_PROP };
OrderWidget.props = { ...OrderWidget.props, ...OMR_PROP };
// keys of a line printed with a design (omReceiptLine)
Orderline.props.line.shape = {
    ...Orderline.props.line.shape,
    omAttributes: { type: String, optional: true },
    omQtyAfter: { type: String, optional: true },
    omHideUnitPrice: { type: Boolean, optional: true },
    omHidePriceLine: { type: Boolean, optional: true },
    omNoUnit: { type: Boolean, optional: true },
};

patch(OrderReceipt.prototype, {
    setup() {
        super.setup(...arguments);
        onWillRender(() => {
            this.omr = omReceiptValues(this.props.data, this.props.basic_receipt);
        });
    },
    /** Line given to the Orderline component: the standard one, or the line of the design. */
    omLine(line) {
        return omReceiptLine(this.omr, line, this.omit(line, "customerNote"));
    },
});

patch(ReceiptHeader.prototype, {
    setup() {
        super.setup(...arguments);
        if (this.props.omr?.hide_stock_table) {
            // the table is hidden, or printed by the order info block of the design
            Object.defineProperty(this, "tableName", { get: () => "" });
        }
    },
});
