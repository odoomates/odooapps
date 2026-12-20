import { markup, toRaw } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { formatCurrency } from "@web/core/currency";
import { qrCodeSrc } from "@point_of_sale/utils";
import { code128SvgDataUri } from "@om_pos_receipt_designer/receipt/code128";

const HTML_OPTIONS = [
    "header_text",
    "footer_text",
    "return_policy",
    "header_text_2",
    "footer_text_2",
    "return_policy_2",
];

/**
 * Second-language word of a tax line. The tax group name is data, often already holding the word
 * "Tax" in one of the two languages: the word of the other language is printed beside it, never
 * the same word twice.
 */
function omTaxWord(omr, name) {
    const l2 = omr.l2 && omr.l2.tax;
    if (!l2) {
        return "";
    }
    const lower = (name || "").toLowerCase();
    const has = (word) => word && lower.includes(word.toLowerCase());
    if (!has(l2)) {
        return l2;
    }
    const l1 = omr.l1 && omr.l1.tax;
    return l1 && !has(l1) ? l1 : "";
}

/**
 * Values of the receipt layout for the printed data of an order (export_for_printing with
 * `om_receipt`, the values of the order the printed data does not carry), read by the receipt
 * templates (`omr`). The point of sale and the preview of the designer call it with the same data,
 * so the screen, the printed ticket, the emailed receipt and the preview show the same receipt.
 * Returns false when the point of sale prints the standard receipt.
 */
export function omReceiptValues(data, basic = false) {
    const source = data?.om_receipt;
    if (!source) {
        return false;
    }
    // the basic receipt (gift receipt without prices) has its own layout, else the one of the receipt
    const options = (basic && source.gift_options) || source.options;
    if (!options) {
        return false;
    }
    if (options.stock_receipt) {
        // the standard receipt without "Powered by"
        return { stock: true, design: false, show_powered_by: false };
    }
    const omr = { ...options, design: true, stock: false };
    for (const key of HTML_OPTIONS) {
        omr[key] = options[key] ? markup(options[key]) : false;
    }
    // the rules of the layout are the text of a <style> element: never parsed as HTML
    omr.css = String(options.css || "");
    omr.root_class = `om-receipt ${options.scope}`;
    const header = data.headerData || {};
    const company = header.company || {};
    const fmt = (amount) => formatCurrency(amount, source.currency_id);
    const taxTotals = data.taxTotals || {};
    const sign = taxTotals.order_sign || 1;
    omr.basic = Boolean(basic || options.hide_prices);
    omr.company_name = company.name || false;

    // header and order info
    omr.hide_ticket = options.info_style !== "standard";
    omr.hide_ref = !options.show_order_ref;
    omr.hide_date = !options.show_date;
    omr.hide_cashier = !options.show_cashier || options.info_style !== "standard";
    omr.hide_tracking = options.info_style !== "standard" && !options.big_order_number;
    omr.hide_stock_table = !options.show_table || options.info_style !== "standard";
    omr.logo_url = `/web/image/res.company/${company.id}/logo/256x256`;
    const reference = data.name || "";
    const parts = reference.split("-");
    omr.ref_no = reference;
    omr.store_no = String(source.config_id || "");
    omr.till_no = parts.length > 2 ? parts[1] : "";
    omr.trans_no = parts[parts.length - 1];
    omr.tracking_no = header.trackingNumber || "";
    omr.cashier = options.show_cashier ? data.cashier || "" : "";
    omr.date = data.date || "";
    omr.table_name = (options.show_table && header.table) || false;
    omr.guests = header.customer_count || false;
    const date = source.date;
    omr.date_weekday =
        date && date.setLocale
            ? date
                  .toLocal()
                  .setLocale((omr.lang1 || "en_US").replace("_", "-"))
                  .toFormat("yyyy/MM/dd(ccc) HH:mm")
            : "";
    omr.customer = (options.show_customer && source.partner) || false;
    omr.customer_address = (options.show_customer_address && source.partner?.address) || false;

    // company details of the design, in the header or the footer
    omr.company_header = options.company_position === "header";
    omr.company_footer = options.company_position === "footer";
    omr.shop_name = source.shop_name || false;
    omr.address = [company.street, company.city, source.state_code, company.zip].filter(Boolean).join(", ");
    const vatLabel = company.country_id?.vat_label;
    omr.vat_text = !company.vat
        ? false
        : vatLabel
        ? _t("%(vatLabel)s: %(vatId)s", { vatLabel, vatId: company.vat })
        : _t("Tax ID: %(vatId)s", { vatId: company.vat });
    omr.company_phone = company.phone || false;
    omr.company_email = company.email || false;
    omr.company_website = company.website || false;

    // lines
    omr.designed_lines = options.lines_style !== "standard";
    omr.hide_line_note = !options.show_line_note;
    omr.qty_after = options.qty_position === "after";
    omr.qty_x_price = options.show_unit_price && options.unit_price_format === "qty_x_price";
    omr.hide_unit_price = !options.show_unit_price;
    const strip = options.amount_symbol === "totals";
    const symbol = source.currency_symbol;
    const unstrip = (text) => (strip && symbol && text ? text.replace(symbol, "").trim() : text || "");
    omr.line_info = new Map();
    omr.lines = (data.orderlines || []).map((line, index) => {
        const extra = source.lines[index] || {};
        let name = line.productName || "";
        let attributes = false;
        if (options.line_indent && extra.attributes) {
            name = extra.product_name || name;
            attributes = extra.attributes;
        }
        if (options.show_internal_ref && extra.default_code) {
            name = `[${extra.default_code}] ${name}`;
        }
        const comboChild = Boolean(line.comboParent);
        const qtyText = line.qty || "";
        // the unit of the line as the POS gives it, so that a unit other than the product's is shown
        const uom = extra.unit || line.unit || "";
        const showUom = Boolean(uom);
        const hasDiscount = Boolean(line.discount) && line.discount !== "0";
        const info = {
            key: index,
            name,
            attributes,
            combo_child: comboChild,
            discount: options.show_line_discount && !omr.basic && !comboChild && hasDiscount && line.discount,
            note: (options.show_line_note && line.customerNote) || false,
            qty_text: qtyText,
            om_qty: showUom ? `${qtyText} ${uom}` : qtyText,
            // a combo is priced on its items
            om_price: !line.price ? "" : showUom ? `${unstrip(line.unitPrice)} / ${uom}` : unstrip(line.unitPrice),
            om_total: unstrip(line.price === "free" ? _t("Free") : line.price),
        };
        // the printed lines may reach the components through reactive proxies: keyed by the line itself
        omr.line_info.set(toRaw(line), info);
        return info;
    });

    // totals and payments
    omr.designed_totals = options.totals_style !== "standard";
    omr.taxes = [];
    if (taxTotals.has_tax_groups) {
        for (const subtotal of taxTotals.subtotals) {
            for (const group of subtotal.tax_groups) {
                omr.taxes.push({
                    id: group.id,
                    name: group.group_name,
                    word: omTaxWord(omr, group.group_name),
                    base: fmt(group.base_amount_currency),
                    amount: fmt(group.tax_amount_currency),
                });
            }
        }
    }
    omr.has_taxes = omr.taxes.length > 0;
    omr.hide_subtotal = !options.show_subtotal;
    omr.hide_tax_groups = options.tax_display !== "standard";
    omr.tax_total = options.tax_display === "total" && omr.has_taxes;
    omr.tax_table = options.tax_display === "table" && omr.has_taxes;
    omr.tax_included = options.tax_display === "included" && omr.has_taxes;
    omr.subtotal = fmt(sign * (taxTotals.base_amount_currency || 0));
    omr.tax_amount = fmt(taxTotals.tax_amount_currency || 0);
    omr.total = fmt(sign * (taxTotals.order_total || 0));
    const rounding = (data.show_rounding && taxTotals.order_rounding) || 0;
    omr.rounding = (options.show_rounding && rounding && fmt(sign * rounding)) || false;
    omr.to_pay = (rounding && fmt(sign * (taxTotals.order_total + rounding))) || false;
    omr.hide_rounding = !options.show_rounding || omr.designed_totals;
    omr.hide_payments = !options.show_payments || omr.designed_totals;
    omr.hide_change = !options.show_change || omr.designed_totals;
    omr.change = (options.show_change && data.show_change && fmt(data.order_change)) || false;
    const discount = data.total_discount;
    omr.savings = (options.show_savings && discount && fmt(Math.abs(discount))) || false;
    omr.item_count = false;
    if (options.show_item_count) {
        const count = source.lines
            .filter((line) => !line.combo_child)
            .reduce((sum, line) => sum + line.qty, 0);
        omr.item_count = Number.isInteger(count) ? String(count) : String(Math.round(count * 1000) / 1000);
    }
    const payments = data.paymentlines || [];
    omr.payments = payments.map((payment, index) => {
        const extra = source.payments[index] || {};
        const card = extra.card_no || "";
        return {
            index,
            name: payment.name || "",
            amount: fmt(payment.amount),
            card: options.payment_style === "card" && card ? `**** ${card.slice(-4)}` : false,
            card_label: extra.card_brand || omr.l1.card,
        };
    });
    omr.tendered = fmt(payments.reduce((sum, payment) => sum + payment.amount, 0));

    // QR code, invoice request and barcode
    const baseUrl = data.base_url || "";
    const ticketUrl = `${baseUrl}/pos/ticket/`;
    let qrValue = false;
    if (options.qr_mode === "invoice" && source.finalized) {
        qrValue = source.access_token
            ? `${baseUrl}/pos/ticket/validate?access_token=${source.access_token}`
            : ticketUrl;
    } else if (options.qr_mode === "portal") {
        qrValue = `${baseUrl}/my`;
    } else if (options.qr_mode === "url" || options.qr_mode === "text") {
        qrValue = options.qr_value || false;
    }
    const selfInvoicing = Boolean(company.point_of_sale_use_ticket_qr_code && source.finalized);
    omr.qr_invoice = Boolean(options.invoice_qr === "merge" && qrValue && selfInvoicing && !omr.basic);
    if (omr.qr_invoice) {
        // the invoice request of the standard receipt: the ticket portal and the code of the order
        qrValue = ticketUrl;
    }
    omr.qr_image = qrValue ? qrCodeSrc(qrValue) : false;
    omr.portal_url = `${baseUrl}/pos/ticket`;
    omr.ticket_code = data.ticket_code || "";
    omr.hide_stock_qr =
        options.qr_mode === "invoice" || options.invoice_qr === "hide" || omr.qr_invoice;
    omr.barcode_image = options.show_barcode && reference ? code128SvgDataUri(reference) : false;
    omr.barcode_text = reference;
    omr.footer_website = (options.show_footer_website && company.website) || false;
    return omr;
}

/**
 * Line of the receipt as the Orderline component prints it: the standard line without a design,
 * else the line with the options of the design (name, discount, quantity and unit price).
 */
export function omReceiptLine(omr, line, printed) {
    const info = omr && omr.design && omr.line_info.get(toRaw(line));
    if (!info) {
        return printed;
    }
    const result = { ...printed, productName: info.name };
    if (!omr.show_line_discount) {
        result.discount = "";
    }
    if (info.attributes) {
        result.omAttributes = info.attributes;
    }
    if (omr.qty_after) {
        result.omQtyAfter = info.om_qty;
    }
    if (omr.hide_unit_price) {
        result.omHideUnitPrice = true;
        if (omr.qty_after) {
            // nothing left on the line under the name
            result.omHidePriceLine = true;
        }
    } else if (omr.qty_x_price) {
        result.omNoUnit = true;
    }
    return result;
}
