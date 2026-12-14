import { onWillRender } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { OrderReceipt } from "@point_of_sale/app/screens/receipt_screen/receipt/order_receipt";
import { ReceiptHeader } from "@point_of_sale/app/screens/receipt_screen/receipt/receipt_header/receipt_header";
import { OrderDisplay } from "@point_of_sale/app/components/order_display/order_display";
import { Orderline } from "@point_of_sale/app/components/orderline/orderline";
import { omReceiptValues } from "@om_pos_receipt_designer/receipt/receipt_values";

/**
 * Receipt designer on top of the standard receipt components: the receipt reads the layout values
 * (`omr`) of the order's point of sale; without a layout `omr` is false and the receipt is the
 * standard one. The header, the lines and each line get the same values through an `omr` prop.
 */
const OMR_PROP = { omr: { type: [Object, Boolean], optional: true } };
ReceiptHeader.props = { ...ReceiptHeader.props, ...OMR_PROP };
OrderDisplay.props = { ...OrderDisplay.props, ...OMR_PROP };
Orderline.props = { ...Orderline.props, ...OMR_PROP };

patch(OrderReceipt.prototype, {
    setup() {
        super.setup(...arguments);
        onWillRender(() => {
            this.omr = omReceiptValues(this.props.order, this.props.basic_receipt);
        });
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

patch(Orderline.prototype, {
    get lineScreenValues() {
        const vals = super.lineScreenValues;
        const omr = this.props.omr;
        const info = omr?.design && this.props.mode === "receipt" && omr.line_info[this.line.uuid];
        if (!info) {
            return vals;
        }
        vals.name = info.name;
        vals.attributeString = info.attributes;
        if (!omr.show_line_discount) {
            vals.discount = false;
        }
        vals.omQtyPrice = omr.qty_x_price && vals.displayPriceUnit && info.qty_price;
        if (omr.hide_unit_price) {
            vals.displayPriceUnit = false;
        }
        vals.omQty = info.qty_text;
        return vals;
    },
});
