import { _t } from "@web/core/l10n/translation";
import { currencies, formatCurrency } from "@web/core/currency";
import { deserializeDateTime, formatDate, formatDateTime } from "@web/core/l10n/dates";
import { floatIsZero, formatFloat, roundPrecision } from "@web/core/utils/numbers";
import { qrCodeSrc } from "@point_of_sale/utils";

const { DateTime } = luxon;

function invertMethod(method) {
    return { UP: "DOWN", DOWN: "UP", "HALF-UP": "HALF-DOWN", "HALF-DOWN": "HALF-UP" }[method] || method;
}

/**
 * Printed data of an order (export_for_printing of the point of sale, with the `om_receipt` values of
 * the receipt layout), built from the values sent by the server (pos.order._om_receipt_preview_data).
 * The computations mirror the order models of the point of sale (pos_order.js, pos_order_line.js), so
 * the receipt components render the preview the way they print the receipt of the order.
 */
export function makeReceiptData(data, { options = false, giftOptions = false } = {}) {
    const currencyId = data.currency_id;
    const decimals = data.currency_decimal_places;
    const config = data.config;
    const company = data.company;
    const isTotal = config.iface_tax_included === "total";
    const fmt = (amount) => formatCurrency(amount, currencyId);
    const finalized = data.state !== "draft";

    // totals, rounding and change (taxTotals, get_change)
    const taxTotals = { ...data.tax_totals };
    const sign = taxTotals.order_sign;
    let orderRounding = 0;
    let remaining = taxTotals.order_total;
    const roundedRemaining = (amount) => {
        amount = roundPrecision(amount, data.currency_rounding);
        let method = config.rounding_method.rounding_method;
        if (amount < 0 && !floatIsZero(amount, decimals)) {
            method = invertMethod(method);
        }
        if (floatIsZero(amount, decimals)) {
            return 0;
        }
        return roundPrecision(amount, config.rounding_method.rounding, method);
    };
    const payments = data.payments.filter((payment) => !payment.is_change);
    payments.forEach((payment, index) => {
        const paymentAmount = sign * payment.amount;
        if (index === payments.length - 1 && config.cash_rounding && config.rounding_method) {
            const rounded = roundedRemaining(remaining);
            if (!floatIsZero(paymentAmount - remaining, decimals)) {
                orderRounding = rounded - remaining;
            }
        }
        remaining -= paymentAmount;
    });
    taxTotals.order_rounding = orderRounding;
    taxTotals.order_remaining = remaining;
    if (config.cash_rounding && config.rounding_method) {
        remaining = roundedRemaining(remaining);
    }
    const change = roundPrecision(-sign * remaining, data.currency_rounding);

    // lines (getDisplayData of the order lines)
    const byId = new Map(data.lines.map((line) => [line.id, line]));
    const orderlines = data.lines.map((line) => {
        const parent = line.combo_parent_id && byId.get(line.combo_parent_id);
        const discountStr = line.discount ? line.discount.toString() : "";
        const qty = line.uom_rounding
            ? formatFloat(line.qty, { digits: [69, data.qty_digits] })
            : line.qty.toFixed(0);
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
            oldUnitPrice: "",
            discount: discountStr,
            customerNote: line.customer_note || "",
            comboParent: parent ? parent.full_product_name : "",
            packLotLines: line.lots.map((lot) => `${line.tracking == "lot" ? "Lot Number" : "SN"} ${lot}`),
            price_without_discount: fmt(
                isTotal ? line.unit_no_discount_included : line.unit_no_discount_excluded
            ),
            taxGroupLabels: line.tax_labels,
        };
    });
    const totalDiscount = roundPrecision(
        data.lines.reduce((sum, line) => sum + line.discount_amount, 0),
        data.currency_rounding
    );

    const companyRecord = {
        id: company.id,
        name: company.name,
        street: company.street,
        city: company.city,
        zip: company.zip,
        vat: company.vat,
        phone: company.phone,
        email: company.email,
        website: company.website,
        state_id: company.state_code ? { code: company.state_code } : false,
        country_id: { vat_label: company.vat_label },
        point_of_sale_use_ticket_qr_code: company.point_of_sale_use_ticket_qr_code,
        point_of_sale_ticket_portal_url_display_mode: company.point_of_sale_ticket_portal_url_display_mode,
    };
    const headerData = {
        company: companyRecord,
        cashier: _t("Served by %s", data.cashier),
        header: config.receipt_header,
        trackingNumber: data.tracking_number,
    };
    if (config.module_pos_restaurant) {
        if (data.table_number) {
            headerData.table = data.table_number;
        }
        headerData.customer_count = data.customer_count;
    }
    const baseUrl = config.base_url;
    const dateOrder = deserializeDateTime(data.date_order);
    const partner = data.partner;
    return {
        orderlines,
        taxTotals,
        label_total: _t("TOTAL"),
        label_rounding: _t("Rounding"),
        label_change: _t("CHANGE"),
        label_discounts: _t("Discounts"),
        show_rounding: !floatIsZero(orderRounding, decimals),
        order_rounding: orderRounding,
        show_change: !floatIsZero(change, decimals) && finalized,
        order_change: change,
        paymentlines: payments.map((payment) => ({
            amount: payment.amount,
            name: payment.name,
            ticket: payment.ticket,
        })),
        amount_total: sign * taxTotals.order_total,
        total_discount: totalDiscount,
        name: data.pos_reference,
        generalNote: data.general_note || "",
        cashier: data.cashier,
        date: formatDateTime(dateOrder),
        pos_qr_code:
            company.point_of_sale_use_ticket_qr_code && finalized && qrCodeSrc(`${baseUrl}/pos/ticket/`),
        ticket_code: data.ticket_code,
        base_url: baseUrl,
        footer: config.receipt_footer,
        shippingDate: data.shipping_date && formatDate(DateTime.fromSQL(data.shipping_date)),
        headerData,
        screenName: "ReceiptScreen",
        om_receipt: {
            options,
            gift_options: giftOptions,
            config_id: config.id,
            shop_name: config.name,
            currency_id: currencyId,
            currency_symbol: currencies[currencyId]?.symbol || "",
            finalized,
            access_token: data.access_token,
            date: DateTime.fromSQL(data.date_order, { zone: "utc" }),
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
            payments: payments.map((payment) => ({
                card_no: payment.card_no || "",
                card_brand: payment.card_brand || "",
            })),
        },
    };
}

/** formatCurrency prop of the receipt (env.utils.formatCurrency of the point of sale). */
export function receiptFormatCurrency(currencyId) {
    return (value, hasSymbol = true) => formatCurrency(value, currencyId, { noSymbol: !hasSymbol });
}
