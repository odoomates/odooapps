import { patch } from "@web/core/utils/patch";
import { PosOrder } from "@point_of_sale/app/models/pos_order";

/**
 * Values of the order that the printed data of the receipt does not carry (customer, product
 * names and codes, card numbers...), for the receipt layout of the point of sale. Same keys as the
 * preview of the designer builds from the order on the server (receipt_order.js).
 */
export function omReceiptSource(order) {
    const config = order.config;
    const partner = order.partner_id;
    const address = partner
        ? [partner.street, [partner.zip, partner.city].filter(Boolean).join(" ")].filter(Boolean).join(", ")
        : "";
    return {
        options: config._om_receipt || false,
        gift_options: config._om_gift_receipt || false,
        config_id: config.id,
        shop_name: config.name || "",
        currency_id: order.currency.id,
        currency_symbol: order.currency.symbol || "",
        finalized: Boolean(order.finalized),
        access_token: order.access_token || "",
        date: order.date_order ? luxon.DateTime.fromSQL(order.date_order, { zone: "utc" }) : false,
        state_code: order.company?.state_id?.code || false,
        partner: partner
            ? {
                  name: partner.name || "",
                  parent_name: partner.parent_name || false,
                  address,
                  vat: partner.vat || false,
                  phone: partner.phone || partner.mobile || false,
              }
            : false,
        lines: order.getSortedOrderlines().map((line) => {
            const product = line.product_id;
            const name = product?.name || "";
            const full = line.get_full_product_name();
            const attributes =
                full.startsWith(`${name} (`) && full.endsWith(")") ? full.slice(name.length + 2, -1) : "";
            return {
                product_name: name,
                attributes,
                default_code: product?.default_code || false,
                qty: line.qty,
                unit: line.get_unit?.()?.name || "",
                combo_child: Boolean(line.combo_parent_id),
            };
        }),
        payments: order.payment_ids
            .filter((payment) => !payment.is_change)
            .map((payment) => ({ card_no: payment.card_no || "", card_brand: payment.card_brand || "" })),
    };
}

patch(PosOrder.prototype, {
    export_for_printing() {
        const result = super.export_for_printing(...arguments);
        if (this.config._om_receipt || this.config._om_gift_receipt) {
            // read by the receipt templates of the layout (omReceiptValues)
            result.om_receipt = omReceiptSource(this);
        }
        return result;
    },
});
