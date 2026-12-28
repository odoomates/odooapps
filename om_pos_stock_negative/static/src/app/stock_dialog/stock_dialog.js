import { Component } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";

export class OmStockDialog extends Component {
    static template = "om_pos_stock_negative.StockDialog";
    static components = { Dialog };
    static props = {
        shortages: Array,
        canOverride: Boolean,
        location: { type: String, optional: true },
        formatQuantity: Function,
        getPayload: Function,
        close: Function,
    };

    answer(value) {
        this.props.getPayload(value);
        this.props.close();
    }
}
