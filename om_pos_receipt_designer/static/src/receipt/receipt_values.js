/** @odoo-module **/

import { markup } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { sprintf } from "@web/core/utils/strings";
import { code128SvgDataUri } from "@om_pos_receipt_designer/receipt/code128";

const { DateTime } = luxon;

const HTML_OPTIONS = [
    "header_text",
    "footer_text",
    "return_policy",
    "header_text_2",
    "footer_text_2",
    "return_policy_2",
];

/**
 * QR code as an SVG data URI, drawn in the browser like the invoice QR code of the receipt
 * (_get_qr_code_data of the order in the point of sale).
 */
export function omQrCodeSrc(value) {
    if (!value || !window.ZXing) {
        return false;
    }
    const writer = new window.ZXing.BrowserQRCodeSvgWriter();
    const svg = new XMLSerializer().serializeToString(writer.write(value, 150, 150));
    return "data:image/svg+xml;base64," + window.btoa(svg);
}

/**
 * Lines of a product name, as the point of sale wraps them on the receipt
 * (generate_wrapped_product_name of the order line).
 */
export function omWrapName(name) {
    const MAX_LENGTH = 24;
    const wrapped = [];
    let current = "";
    while (name.length > 0) {
        let space = name.indexOf(" ");
        if (space === -1) {
            space = name.length;
        }
        if (current.length + space > MAX_LENGTH) {
            if (current.length) {
                wrapped.push(current);
            }
            current = "";
        }
        current += name.slice(0, space + 1);
        name = name.slice(space + 1);
    }
    if (current.length) {
        wrapped.push(current);
    }
    return wrapped;
}

/**
 * Second-language word of a tax line. The tax name is data, often already holding the word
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

/** Quantity as the receipt prints it (rounded to the decimals of the units of measure). */
function omRoundQty(qty, pos) {
    const digits = pos.dp["Product Unit of Measure"];
    return Math.round(qty * Math.pow(10, digits)) / Math.pow(10, digits);
}

/**
 * Values of the receipt layout for the printed data of an order (export_for_printing with
 * `om_receipt`, the values of the order the printed data does not carry), read by the receipt
 * templates (`omr`). The point of sale and the preview of the designer call it with the same data,
 * so the screen, the printed ticket, the emailed receipt and the preview show the same receipt.
 * `pos` gives the formatting of the point of sale (format_currency, dp).
 * Returns false when the point of sale prints the standard receipt.
 */
export function omReceiptValues(receipt, pos) {
    const source = receipt && receipt.om_receipt;
    if (!source || !source.options) {
        return false;
    }
    const options = source.options;
    if (options.stock_receipt) {
        // the standard receipt, with "Powered by Odoo"
        return { stock: true, design: false, show_powered_by: Boolean(options.show_powered_by) };
    }
    const omr = { ...options, design: true, stock: false };
    for (const key of HTML_OPTIONS) {
        omr[key] = options[key] ? markup(options[key]) : false;
    }
    // the rules of the layout are the text of a <style> element: never parsed as HTML
    omr.css = String(options.css || "");
    omr.root_class = `om-receipt ${options.scope}`;
    const company = receipt.company || {};
    const fmt = (amount) => pos.format_currency(amount);
    omr.basic = Boolean(options.hide_prices);
    omr.company_name = company.name || false;
    omr.logo_url = company.logo || false;

    // header and order info
    omr.hide_ticket = options.info_style !== "standard";
    omr.hide_ref = !options.show_order_ref;
    omr.hide_date = !options.show_date;
    omr.hide_cashier = !options.show_cashier || options.info_style !== "standard";
    omr.hide_stock_table = !options.show_table || options.info_style !== "standard";
    const reference = receipt.name || "";
    const parts = reference.split("-");
    omr.ref_no = reference;
    omr.store_no = String(source.config_id || "");
    omr.till_no = parts.length > 2 ? parts[1] : "";
    omr.trans_no = parts[parts.length - 1];
    omr.big_number = options.big_order_number ? String(Number(omr.trans_no) || omr.trans_no) : false;
    omr.cashier = options.show_cashier ? receipt.cashier || "" : "";
    const date = receipt.date || {};
    omr.date = date.localestring || date.validation_date || "";
    omr.table_name = (options.show_table && receipt.table) || false;
    omr.guests = receipt.customer_count || false;
    const when = source.date ? DateTime.fromISO(source.date) : false;
    omr.date_weekday =
        when && when.isValid
            ? when.setLocale((omr.lang1 || "en_US").replace("_", "-")).toFormat("yyyy/MM/dd(ccc) HH:mm")
            : "";
    omr.customer = (options.show_customer && source.partner) || false;
    omr.customer_address = (options.show_customer_address && source.partner && source.partner.address) || false;

    // company details of the design, in the header or the footer
    omr.company_header = options.company_position === "header";
    omr.company_footer = options.company_position === "footer";
    omr.shop_name = source.shop_name || false;
    omr.address = [source.company_street, source.company_city, source.state_code, source.company_zip]
        .filter(Boolean)
        .join(", ");
    omr.vat_text = company.vat ? sprintf(_t("%s: %s"), company.vat_label || _t("Tax ID"), company.vat) : false;
    omr.company_phone = company.phone || false;
    omr.company_email = company.email || false;
    omr.company_website = company.website || false;

    // lines
    omr.designed_lines = options.lines_style !== "standard";
    omr.qty_after = options.qty_position === "after";
    omr.hide_unit_price = !options.show_unit_price;
    const strip = options.amount_symbol === "totals";
    const symbol = source.currency_symbol;
    const unstrip = (text) => (strip && symbol && text ? text.replace(symbol, "").trim() : text || "");
    const unitUom = omr.unit_uom;
    omr.lines = (receipt.orderlines || []).map((line, index) => {
        const extra = source.lines[index] || {};
        let name = extra.full_name || line.product_name || "";
        let attributes = false;
        if (options.line_indent && extra.attributes) {
            name = extra.product_name || name;
            attributes = extra.attributes;
        }
        if (options.show_internal_ref && extra.default_code) {
            name = `[${extra.default_code}] ${name}`;
        }
        const qtyText = String(omRoundQty(line.quantity, pos));
        const uom = line.is_in_unit ? "" : line.unit_name || "";
        const showUom = Boolean(uom) && uom !== unitUom;
        const unitPrice = unstrip(fmt(line.price_display_one));
        return {
            key: index,
            name,
            attributes,
            combo_child: false,
            discount: options.show_line_discount && !omr.basic && line.discount ? line.discount : false,
            note: (options.show_line_note && line.customer_note) || false,
            qty_text: qtyText,
            om_qty: showUom ? `${qtyText} ${uom}` : qtyText,
            om_price: showUom ? `${unitPrice}/${uom}` : unitPrice,
            om_total: unstrip(fmt(line.price_display)),
        };
    });

    // totals and payments
    omr.designed_totals = options.totals_style !== "standard";
    omr.taxes = (receipt.tax_details || []).map((detail) => ({
        id: detail.tax.id,
        name: detail.name,
        word: omTaxWord(omr, detail.name),
        base: fmt(detail.base),
        amount: fmt(detail.amount),
    }));
    omr.has_taxes = omr.taxes.length > 0;
    omr.hide_subtotal = !options.show_subtotal;
    omr.hide_tax_groups = options.tax_display !== "standard";
    omr.tax_total = options.tax_display === "total" && omr.has_taxes;
    omr.tax_table = options.tax_display === "table" && omr.has_taxes;
    omr.tax_included = options.tax_display === "included" && omr.has_taxes;
    omr.subtotal = fmt(receipt.total_without_tax || 0);
    omr.tax_amount = fmt(receipt.total_tax || 0);
    omr.total = fmt(receipt.total_with_tax || 0);
    const rounding = receipt.total_rounded !== receipt.total_with_tax ? receipt.rounding_applied || 0 : 0;
    omr.rounding = (options.show_rounding && rounding && fmt(rounding)) || false;
    omr.to_pay = (rounding && fmt(receipt.total_rounded)) || false;
    omr.hide_rounding = !options.show_rounding || omr.designed_totals;
    omr.hide_payments = !options.show_payments || omr.designed_totals;
    omr.hide_change = !options.show_change || omr.designed_totals;
    omr.change = (options.show_change && receipt.change && fmt(receipt.change)) || false;
    const discount = receipt.total_discount;
    omr.savings = (options.show_savings && discount && fmt(Math.abs(discount))) || false;
    omr.item_count = false;
    if (options.show_item_count) {
        const count = (receipt.orderlines || []).reduce((sum, line) => sum + line.quantity, 0);
        omr.item_count = Number.isInteger(count) ? String(count) : String(Math.round(count * 1000) / 1000);
    }
    const payments = receipt.paymentlines || [];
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
    const baseUrl = source.base_url || "";
    const ticketUrl = `${baseUrl}/pos/ticket/validate?access_token=${source.access_token}`;
    let qrValue = false;
    if (options.qr_mode === "invoice" && source.finalized) {
        qrValue = source.access_token ? ticketUrl : `${baseUrl}/pos/ticket`;
    } else if (options.qr_mode === "portal") {
        qrValue = `${baseUrl}/my`;
    } else if (options.qr_mode === "url" || options.qr_mode === "text") {
        qrValue = options.qr_value || false;
    }
    // self-invoicing: the receipt prints an invoice request
    const selfInvoicing = Boolean(receipt.pos_qr_code);
    omr.qr_invoice = Boolean(options.invoice_qr === "merge" && qrValue && selfInvoicing && !omr.basic);
    if (omr.qr_invoice) {
        // the invoice request of the standard receipt: its QR code
        qrValue = ticketUrl;
    }
    omr.qr_image = qrValue ? omQrCodeSrc(qrValue) : false;
    omr.hide_stock_qr = options.qr_mode === "invoice" || options.invoice_qr === "hide" || omr.qr_invoice;
    omr.barcode_image = options.show_barcode && reference ? code128SvgDataUri(reference) : false;
    omr.barcode_text = reference;
    omr.footer_website = (options.show_footer_website && company.website) || false;
    return omr;
}

/**
 * Printed data of the receipt for the templates: the data of the point of sale without a design,
 * else a copy with the lines and the table as the options of the design print them.
 * Returns { receipt, omr }.
 */
export function omReceiptState(receipt, pos) {
    const omr = omReceiptValues(receipt, pos);
    if (!omr || !omr.design) {
        return { receipt, omr };
    }
    const result = { ...receipt };
    if (omr.hide_stock_table) {
        // printed by the order info block of the design, or hidden
        result.table = false;
        result.customer_count = false;
    }
    if (!omr.designed_lines) {
        const source = receipt.om_receipt;
        result.orderlines = (receipt.orderlines || []).map((line, index) => {
            const info = omr.lines[index];
            const extra = source.lines[index] || {};
            const copy = { ...line, omDesign: true };
            if (info.name !== (extra.full_name || line.product_name)) {
                copy.product_name_wrapped = omWrapName(info.name);
            }
            copy.omAttributes = info.attributes;
            if (!omr.show_line_note) {
                copy.customer_note = "";
            }
            copy.omBasic = omr.basic;
            copy.omHideDiscount = !omr.show_line_discount;
            copy.omQtyAfter = omr.qty_after ? info.om_qty : false;
            copy.omHideUnitPrice = omr.hide_unit_price || omr.basic;
            // nothing left on the line under the name (a single unit without prices: like a simple line)
            copy.omHidePriceLine =
                copy.omHideUnitPrice &&
                (omr.qty_after || (omr.basic && line.quantity === 1 && line.is_in_unit));
            return copy;
        });
    }
    return { receipt: result, omr };
}
