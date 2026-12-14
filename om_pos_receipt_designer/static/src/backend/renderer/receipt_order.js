/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { currencies } from "@web/core/currency";
import { deserializeDateTime, formatDate, formatDateTime } from "@web/core/l10n/dates";
import { floatIsZero, formatFloat, roundPrecision } from "@web/core/utils/numbers";
import { formatMonetary } from "@web/views/fields/formatters";
import { qrCodeSrc } from "@point_of_sale/utils";

const { DateTime } = luxon;

/**
 * Rounding of the order for cash rounding (get_rounding_applied of the order in the point of sale).
 */
function roundingApplied(data, total, paid) {
    const config = data.config;
    const rounding = config.rounding_method;
    if (!config.cash_rounding || !rounding) {
        return 0;
    }
    const last = data.payments.at(-1);
    if (config.only_round_cash_method && !(last && last.is_cash_count)) {
        return 0;
    }
    let method = rounding.rounding_method;
    let remaining = total - paid;
    const sign = total > 0 ? 1.0 : -1.0;
    if (((total < 0 && remaining > 0) || (total > 0 && remaining < 0)) && method !== "HALF-UP") {
        method = method === "UP" ? "DOWN" : "UP";
    }
    remaining *= sign;
    const rounded = roundPrecision(remaining, rounding.rounding);
    let applied = rounded - remaining;
    if (floatIsZero(applied, data.currency_decimal_places)) {
        return 0;
    } else if (Math.abs(total) < rounding.rounding) {
        return 0;
    } else if (method === "UP" && applied < 0 && remaining > 0) {
        applied += rounding.rounding;
    } else if (method === "UP" && applied > 0 && remaining < 0) {
        applied -= rounding.rounding;
    } else if (method === "DOWN" && applied > 0 && remaining > 0) {
        applied -= rounding.rounding;
    } else if (method === "DOWN" && applied < 0 && remaining < 0) {
        applied += rounding.rounding;
    } else if (method === "HALF-UP" && applied === rounding.rounding / -2) {
        applied += rounding.rounding;
    }
    return sign * applied;
}

/**
 * Printed data of an order (export_for_printing of the point of sale, with the `om_receipt` values of
 * the receipt layout), built from the values sent by the server (pos.order._om_receipt_preview_data).
 * The computations mirror the order models of the point of sale (models.js), so the receipt
 * components render the preview the way they print the receipt of the order.
 */
export function makeReceiptData(data, { options = false } = {}) {
    const currencyId = data.currency_id;
    const rounding = data.currency_rounding;
    const config = data.config;
    const company = data.company;
    const isTotal = config.iface_tax_included === "total";
    const fmt = (amount) => formatMonetary(amount, { currencyId });
    const finalized = data.state !== "draft";

    // lines (getDisplayData of the order lines)
    const byId = new Map(data.lines.map((line) => [line.id, line]));
    const orderlines = data.lines.map((line) => {
        const parent = line.combo_parent_id && byId.get(line.combo_parent_id);
        const discountStr = "" + line.discount;
        let qty;
        if (line.uom_rounding) {
            const quantity = roundPrecision(line.qty, Math.max(line.uom_rounding, Math.pow(10, -data.qty_digits)));
            qty = formatFloat(quantity, { digits: [69, data.qty_digits] });
        } else {
            qty = roundPrecision(line.qty, 1).toFixed(0);
        }
        let price;
        if (discountStr === "100") {
            price = _t("Free");
        } else if (line.combo_line_ids.length) {
            price = "";
        } else {
            price = fmt(isTotal ? line.price_included : line.price_excluded);
        }
        return {
            productName: line.full_product_name,
            price,
            qty,
            unit: line.uom_name,
            unitPrice: fmt(isTotal ? line.unit_included : line.unit_excluded),
            oldUnitPrice: fmt(false),
            discount: discountStr,
            customerNote: line.customer_note || "",
            comboParent: parent ? parent.full_product_name : undefined,
            pack_lot_lines:
                line.tracking !== "none" &&
                line.lots.map((lot, index) => ({
                    cid: `om${line.id}_${index}`,
                    lot_name: lot,
                    order_line: { product: { tracking: line.tracking } },
                })),
            price_without_discount: fmt(
                isTotal ? line.unit_no_discount_included : line.unit_no_discount_excluded
            ),
            attributes: line.attributes,
        };
    });

    // totals (get_total_without_tax, get_total_tax, get_tax_details of the order)
    const totalWithoutTax = roundPrecision(
        data.lines.reduce((sum, line) => sum + line.price_excluded, 0),
        rounding
    );
    const details = {};
    let lineTaxes = 0;
    for (const line of data.lines) {
        for (const tax of line.tax_details) {
            details[tax.id] = {
                amount: (details[tax.id]?.amount || 0) + tax.amount,
                base: (details[tax.id]?.base || 0) + tax.base,
            };
            lineTaxes += tax.amount;
        }
    }
    let totalTax;
    if (company.tax_calculation_rounding_method === "round_globally") {
        totalTax = Object.values(details).reduce((sum, tax) => sum + roundPrecision(tax.amount, rounding), 0);
    } else {
        totalTax = roundPrecision(lineTaxes, rounding);
    }
    const taxDetails = Object.keys(details).map((id) => ({
        amount: details[id].amount,
        base: details[id].base,
        tax: data.taxes[id],
        name: data.taxes[id].name,
    }));
    const amountTotal = totalWithoutTax + totalTax;
    const totalPaid = roundPrecision(
        data.payments.reduce((sum, payment) => sum + payment.amount, 0),
        rounding
    );
    const totalDiscount = roundPrecision(
        data.lines.reduce(
            (sum, line) =>
                sum +
                (isTotal ? line.unit_no_discount_included : line.unit_no_discount_excluded) *
                    (line.discount / 100) *
                    line.qty,
            0
        ),
        rounding
    );

    const companyRecord = {
        id: company.id,
        name: company.name,
        partner_id: [false, company.partner_name],
        phone: company.phone,
        vat: company.vat,
        email: company.email,
        website: company.website,
        country: { vat_label: company.vat_label },
        point_of_sale_use_ticket_qr_code: company.point_of_sale_use_ticket_qr_code,
        point_of_sale_ticket_unique_code: company.point_of_sale_ticket_unique_code,
    };
    const headerData = {
        company: companyRecord,
        cashier: data.cashier,
        header: config.receipt_header,
        trackingNumber: data.tracking_number,
    };
    if (config.module_pos_restaurant) {
        if (data.table_name) {
            headerData.table = data.table_name;
        }
        headerData.customer_count = data.customer_count;
    }
    const baseUrl = config.base_url;
    const partner = data.partner;
    const result = {
        orderlines,
        paymentlines: data.payments.map((payment) => ({
            amount: payment.amount,
            name: payment.name,
            ticket: payment.ticket,
        })),
        amount_total: amountTotal,
        total_without_tax: totalWithoutTax,
        amount_tax: totalTax,
        total_paid: totalPaid,
        total_discount: totalDiscount,
        rounding_applied: roundingApplied(data, amountTotal, totalPaid),
        tax_details: taxDetails,
        change: data.amount_return,
        name: data.pos_reference,
        invoice_id: null,
        cashier: data.cashier,
        date: formatDateTime(deserializeDateTime(data.date_order)),
        pos_qr_code:
            company.point_of_sale_use_ticket_qr_code &&
            finalized &&
            qrCodeSrc(`${baseUrl}/pos/ticket/validate?access_token=${data.access_token}`),
        ticket_code: company.point_of_sale_ticket_unique_code && finalized && data.ticket_code,
        base_url: baseUrl,
        footer: config.receipt_footer,
        shippingDate: data.shipping_date && formatDate(DateTime.fromSQL(data.shipping_date)),
        headerData,
        om_receipt: {
            options,
            config_id: config.id,
            shop_name: config.name,
            currency_id: currencyId,
            currency_symbol: currencies[currencyId]?.symbol || "",
            finalized,
            access_token: data.access_token,
            date: deserializeDateTime(data.date_order),
            company_street: company.street,
            company_city: company.city,
            company_zip: company.zip,
            state_code: company.state_code,
            partner: partner
                ? {
                      name: partner.name,
                      parent_name: partner.parent_name,
                      address: [partner.street, [partner.zip, partner.city].filter(Boolean).join(" ")]
                          .filter(Boolean)
                          .join(", "),
                      vat: partner.vat,
                      phone: partner.phone || partner.mobile || false,
                  }
                : false,
            lines: data.lines.map((line) => {
                const name = line.product_name;
                const full = line.full_product_name;
                return {
                    product_name: name,
                    attributes:
                        full.startsWith(`${name} (`) && full.endsWith(")")
                            ? full.slice(name.length + 2, -1)
                            : "",
                    default_code: line.default_code,
                    qty: line.qty,
                    combo_child: Boolean(line.combo_parent_id),
                };
            }),
            payments: data.payments.map((payment) => ({
                card_no: "",
                card_brand: payment.card_type || "",
            })),
        },
    };
    if (config.module_pos_restaurant) {
        result.set_tip_after_payment = config.set_tip_after_payment;
        result.isRestaurant = config.module_pos_restaurant;
    }
    return result;
}

/** formatCurrency prop of the receipt (env.utils.formatCurrency of the point of sale). */
export function receiptFormatCurrency(currencyId) {
    return (value, hasSymbol = true) => formatMonetary(value, { currencyId, noSymbol: !hasSymbol });
}
