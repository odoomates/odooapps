/** @odoo-module **/

import { Order } from "point_of_sale.models";
import Registries from "point_of_sale.Registries";

/**
 * Values of the order that the printed data of the receipt does not carry (customer, product
 * names and codes, company address...), for the receipt layout of the point of sale. Same keys as
 * the preview of the designer builds from the order on the server (receipt_order.js).
 */
export function omReceiptSource(order) {
    const pos = order.pos;
    const config = pos.config;
    const partner = order.get_partner();
    const address = partner
        ? [partner.street, [partner.zip, partner.city].filter(Boolean).join(" ")].filter(Boolean).join(", ")
        : "";
    const company = config._om_company || {};
    const date = order.validation_date || order.creation_date;
    const when = date instanceof Date ? date : date ? new Date(date.replace(" ", "T") + "Z") : false;
    return {
        options: config._om_receipt || false,
        config_id: config.id,
        shop_name: config.name || "",
        currency_symbol: pos.currency.symbol || "",
        finalized: Boolean(order.finalized),
        access_token: order.access_token || "",
        base_url: pos.base_url || "",
        date: when && !isNaN(when) ? when.toISOString() : false,
        company_street: company.street || false,
        company_city: company.city || false,
        company_zip: company.zip || false,
        state_code: company.state_code || false,
        partner: partner
            ? {
                  name: partner.name || "",
                  parent_name: partner.parent_name || false,
                  address,
                  vat: partner.vat || false,
                  phone: partner.phone || partner.mobile || false,
              }
            : false,
        lines: order.get_orderlines().map((line) => {
            const product = line.get_product();
            const name = (product && product.display_name) || "";
            const full = line.get_full_product_name();
            return {
                product_name: name,
                full_name: full,
                attributes: full.startsWith(`${name} (`) && full.endsWith(")") ? full.slice(name.length + 2, -1) : "",
                default_code: (product && product.default_code) || false,
            };
        }),
        payments: order.paymentlines
            .filter((payment) => !payment.is_change)
            .map((payment) => ({ card_no: "", card_brand: payment.card_type || "" })),
    };
}

const OmReceiptOrder = (Order) =>
    class OmReceiptOrder extends Order {
        export_for_printing() {
            const result = super.export_for_printing(...arguments);
            if (this.pos.config._om_receipt) {
                // read by the receipt templates of the layout (omReceiptValues)
                result.om_receipt = omReceiptSource(this);
            }
            return result;
        }
    };

Registries.Model.extend(Order, OmReceiptOrder);
