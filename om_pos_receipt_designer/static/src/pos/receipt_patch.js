/** @odoo-module **/

import OrderReceipt from "point_of_sale.OrderReceipt";
import Registries from "point_of_sale.Registries";
import { omReceiptState } from "@om_pos_receipt_designer/receipt/receipt_values";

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
