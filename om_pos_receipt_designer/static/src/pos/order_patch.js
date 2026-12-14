odoo.define("om_pos_receipt_designer.order_patch", function (require) {
    "use strict";

    const models = require("point_of_sale.models");
    const rpc = require("web.rpc");
    const { omWhiteImage } = require("@om_pos_receipt_designer/receipt/receipt_values");

    // company name of a contact, printed with the customer by the designs
    models.load_fields("res.partner", ["parent_name"]);

    // receipt options of the point of sale (layout of the receipt), loaded with the point of sale
    models.load_models(
        [
            {
                label: "om_receipt_designer",
                loaded(self) {
                    return rpc
                        .query({ model: "pos.config", method: "om_receipt_pos_data", args: [[self.config.id]] })
                        .then((data) => {
                            self.config._om_receipt = data.options;
                            self.config._om_company = data.company;
                        });
                },
            },
        ],
        { after: "pos.config" }
    );
    models.load_models(
        [
            {
                label: "om_receipt_logo",
                loaded(self) {
                    // white logo for the dark headers of the designs
                    const options = self.config._om_receipt;
                    if (!options || !options.logo_white_image) {
                        return;
                    }
                    return omWhiteImage(self.company_logo_base64).then((logo) => {
                        self.om_logo_white = logo;
                    });
                },
            },
        ],
        { after: "pictures" }
    );

    /**
     * Values of the order that the printed data of the receipt does not carry (customer, product
     * names and codes, company address...), for the receipt layout of the point of sale. Same keys as
     * the preview of the designer builds from the order on the server (receipt_order.js).
     */
    function omReceiptSource(order) {
        const pos = order.pos;
        const config = pos.config;
        const partner = order.get_client();
        const address = partner
            ? [partner.street, [partner.zip, partner.city].filter(Boolean).join(" ")].filter(Boolean).join(", ")
            : "";
        const company = config._om_company || {};
        // bases of the taxes (the printed tax details of the point of sale carry the amounts only)
        const taxBases = {};
        for (const line of order.get_orderlines()) {
            const priceUnit = line.get_unit_price() * (1.0 - line.get_discount() / 100.0);
            const taxIds = (line.tax_ids || line.get_product().taxes_id).filter((id) => id in pos.taxes_by_id);
            const taxes = line.get_taxes_after_fp(taxIds);
            const all = line.compute_all(taxes, priceUnit, line.get_quantity(), pos.currency.rounding);
            for (const tax of all.taxes) {
                taxBases[tax.id] = (taxBases[tax.id] || 0) + tax.base;
            }
        }
        const date = order.validation_date || order.creation_date;
        const when = date instanceof Date ? date : date ? new Date(date.replace(" ", "T") + "Z") : false;
        return {
            options: config._om_receipt || false,
            config_id: config.id,
            shop_name: config.name || "",
            currency_symbol: pos.currency.symbol || "",
            finalized: Boolean(order.finalized),
            base_url: company.base_url || "",
            logo_white: pos.om_logo_white || false,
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
                    attributes:
                        full.startsWith(`${name} (`) && full.endsWith(")") ? full.slice(name.length + 2, -1) : "",
                    default_code: (product && product.default_code) || false,
                };
            }),
            tax_bases: taxBases,
            payments: order.paymentlines.models
                .filter((payment) => !payment.is_change)
                .map((payment) => ({ card_no: "", card_brand: payment.card_type || "" })),
        };
    }

    const _superOrder = models.Order.prototype;
    models.Order = models.Order.extend({
        export_for_printing() {
            const result = _superOrder.export_for_printing.apply(this, arguments);
            if (this.pos.config._om_receipt) {
                // read by the receipt templates of the layout (omReceiptValues)
                result.om_receipt = omReceiptSource(this);
            }
            return result;
        },
    });

    return { omReceiptSource };
});
