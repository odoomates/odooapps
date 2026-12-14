odoo.define("om_pos_receipt_designer.receipt_patch", function (require) {
    "use strict";

    const OrderReceipt = require("point_of_sale.OrderReceipt");
    const Registries = require("point_of_sale.Registries");
    const { omReceiptState } = require("@om_pos_receipt_designer/receipt/receipt_values");

    /**
     * Receipt designer on top of the standard receipt: the receipt reads the layout values (`omr`) of
     * the order's point of sale from its printed data; without a layout `omr` is false and the
     * receipt is the standard one.
     */
    const OmOrderReceipt = (OrderReceipt) =>
        class OmOrderReceipt extends OrderReceipt {
            _omState() {
                const receipt = super.receipt;
                if (this._omReceipt !== receipt) {
                    this._omReceipt = receipt;
                    this._omValues = omReceiptState(receipt, this.env.pos);
                }
                return this._omValues;
            }
            get receipt() {
                return this._omState().receipt;
            }
            get omr() {
                return this._omState().omr;
            }
        };

    Registries.Component.extend(OrderReceipt, OmOrderReceipt);

    return OmOrderReceipt;
});
