/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { escape } from "@web/core/utils/strings";
import field_utils from "web.field_utils";
import utils from "web.utils";
import { omQrCodeSrc, omWrapName } from "@om_pos_receipt_designer/receipt/receipt_values";

const round_di = utils.round_decimals;
const round_pr = utils.round_precision;

/**
 * Formatting of the point of sale (format_currency of the POS models), for the currency of the
 * order: the receipt templates call it through env.pos.
 */
export function makeReceiptPos(data) {
    const currency = {
        id: data.currency_id,
        symbol: data.currency_symbol,
        position: data.currency_position,
        rounding: data.currency_rounding,
        decimal_places: data.currency_decimal_places,
    };
    const pos = {
        currency,
        dp: { "Product Unit of Measure": data.qty_digits },
        config: data.config,
        format_currency_no_symbol(amount, precision, cur) {
            cur = cur || currency;
            let decimals = cur.decimal_places;
            if (precision && this.dp[precision] !== undefined) {
                decimals = this.dp[precision];
            }
            if (typeof amount === "number") {
                amount = round_di(amount, decimals).toFixed(decimals);
                amount = field_utils.format.float(round_di(amount, decimals), {
                    digits: [69, decimals],
                });
            }
            return amount;
        },
        format_currency(amount, precision) {
            amount = this.format_currency_no_symbol(amount, precision, currency);
            if (currency.position === "after") {
                return amount + " " + (currency.symbol || "");
            }
            return (currency.symbol || "") + " " + amount;
        },
    };
    return pos;
}

/**
 * Rounding of the order for cash rounding (get_rounding_applied of the order in the point of sale).
 */
function roundingApplied(data, total, paid) {
    const config = data.config;
    const rounding = config.rounding_method;
    if (!config.cash_rounding || !rounding) {
        return 0;
    }
    const last = data.payments[data.payments.length - 1];
    if (config.only_round_cash_method && !(last && last.is_cash_count)) {
        return 0;
    }
    let method = rounding.rounding_method;
    let remaining = total - paid;
    const sign = total > 0 ? 1.0 : -1.0;
    if (method !== "HALF-UP" && ((total < 0 && remaining > 0) || (total > 0 && remaining < 0))) {
        method = method === "UP" ? "DOWN" : "UP";
    }
    remaining *= sign;
    const rounded = round_pr(remaining, rounding.rounding);
    let applied = rounded - remaining;
    if (utils.float_is_zero(applied, data.currency_decimal_places)) {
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
 * templates render the preview the way they print the receipt of the order.
 */
export function makeReceiptData(data, { options = false, logo = "" } = {}) {
    const rounding = data.currency_rounding;
    const config = data.config;
    const company = data.company;
    const isTotal = config.iface_tax_included === "total";
    const finalized = data.state !== "draft";

    // lines (export_for_printing of the order lines)
    const orderlines = data.lines.map((line) => ({
        id: line.id,
        quantity: line.qty,
        unit_name: line.uom_name,
        is_in_unit: line.is_in_unit,
        price: isTotal ? line.unit_no_discount_included : line.unit_no_discount_excluded,
        discount: line.discount,
        product_name: line.display_name,
        product_name_wrapped: omWrapName(line.full_product_name),
        price_lst: isTotal ? line.unit_no_discount_included : line.unit_no_discount_excluded,
        display_discount_policy: "with_discount",
        price_display_one: isTotal ? line.unit_included : line.unit_excluded,
        price_display: isTotal ? line.price_included : line.price_excluded,
        price_with_tax: line.price_included,
        price_without_tax: line.price_excluded,
        price_with_tax_before_discount: line.unit_no_discount_included * line.qty,
        customer_note: line.customer_note || "",
        pack_lot_lines:
            line.tracking !== "none" &&
            line.lots.map((lot, index) => ({
                cid: `om${line.id}_${index}`,
                lot_name: lot,
                order_line: { product: { tracking: line.tracking } },
            })),
        unitDisplayPriceBeforeDiscount: isTotal ? line.unit_no_discount_included : line.unit_no_discount_excluded,
    }));

    // totals (get_total_without_tax, get_total_tax, get_tax_details of the order)
    const subtotal = round_pr(
        data.lines.reduce((sum, line) => sum + (isTotal ? line.price_included : line.price_excluded), 0),
        rounding
    );
    const totalWithoutTax = round_pr(
        data.lines.reduce((sum, line) => sum + line.price_excluded, 0),
        rounding
    );
    const details = {};
    let lineTaxes = 0;
    for (const line of data.lines) {
        for (const tax of line.tax_details) {
            details[tax.id] = {
                amount: ((details[tax.id] && details[tax.id].amount) || 0) + tax.amount,
                base: ((details[tax.id] && details[tax.id].base) || 0) + tax.base,
            };
            lineTaxes += tax.amount;
        }
    }
    let totalTax;
    if (company.tax_calculation_rounding_method === "round_globally") {
        totalTax = Object.values(details).reduce((sum, tax) => sum + round_pr(tax.amount, rounding), 0);
    } else {
        totalTax = round_pr(lineTaxes, rounding);
    }
    const taxDetails = Object.keys(details).map((id) => ({
        amount: details[id].amount,
        base: details[id].base,
        tax: data.taxes[id],
        name: data.taxes[id].name,
    }));
    const totalWithTax = totalWithoutTax + totalTax;
    const totalPaid = round_pr(
        data.payments.reduce((sum, payment) => sum + payment.amount, 0),
        rounding
    );
    const totalDiscount = round_pr(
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
    const roundingValue = roundingApplied(data, totalWithTax, totalPaid);
    // the order was validated at its date: printed like the receipt of a new order
    const date = moment.utc(data.date_order).local();
    const baseUrl = config.base_url;
    const partner = data.partner;
    const result = {
        orderlines,
        paymentlines: data.payments.map((payment) => ({
            cid: `om${payment.id}`,
            amount: payment.amount,
            name: payment.name,
            ticket: utils.Markup(escape(payment.ticket || "").replace(/\n/g, "<br />")),
        })),
        subtotal,
        total_with_tax: totalWithTax,
        total_rounded: totalWithTax + roundingValue,
        total_without_tax: totalWithoutTax,
        total_tax: totalTax,
        total_paid: totalPaid,
        total_discount: totalDiscount,
        rounding_applied: roundingValue,
        tax_details: taxDetails,
        change: data.amount_return,
        name: data.pos_reference,
        partner: partner || null,
        invoice_id: null,
        cashier: data.cashier,
        date: {
            localestring: field_utils.format.datetime(date, {}, { timezone: false }),
            validation_date: date.toDate(),
        },
        company: {
            email: company.email,
            website: company.website,
            company_registry: company.company_registry,
            contact_address: company.partner_name,
            vat: company.vat,
            vat_label: company.vat_label || _t("Tax ID"),
            name: company.name,
            phone: company.phone,
            logo,
        },
        pos_qr_code:
            company.point_of_sale_use_ticket_qr_code &&
            finalized &&
            omQrCodeSrc(`${baseUrl}/pos/ticket/validate?access_token=${data.access_token}`),
        header: config.receipt_header || "",
        footer: config.receipt_footer || "",
    };
    if (config.module_pos_restaurant) {
        if (config.iface_floorplan) {
            result.table = data.table_name;
        }
        result.customer_count = data.customer_count;
    }
    result.om_receipt = {
        options,
        config_id: config.id,
        shop_name: config.name,
        currency_symbol: data.currency_symbol || "",
        finalized,
        access_token: data.access_token,
        base_url: baseUrl,
        date: date.toISOString(),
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
            const name = line.display_name;
            const full = line.full_product_name;
            return {
                product_name: name,
                full_name: full,
                attributes: full.startsWith(`${name} (`) && full.endsWith(")") ? full.slice(name.length + 2, -1) : "",
                default_code: line.default_code,
            };
        }),
        payments: data.payments.map((payment) => ({
            card_no: "",
            card_brand: payment.card_type || "",
        })),
    };
    return result;
}
