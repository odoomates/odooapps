import { Component, useProps, t } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";

export class OmStockDialog extends Component {
    static template = "om_pos_stock_negative.StockDialog";
    static components = { Dialog };
    props = useProps({
        shortages: t.array(),
        canOverride: t.boolean(),
        location: t.string().optional(""),
        formatQuantity: t.function(),
        getPayload: t.function(),
        close: t.function(),
    });

    answer(value) {
        this.props.getPayload(value);
        this.props.close();
    }
}
