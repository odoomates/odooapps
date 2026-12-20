import { markup } from "@odoo/owl";
import { formatCurrency } from "@web/core/currency";
import { generateQRCodeDataUrl } from "@point_of_sale/utils";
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
 * Receipt layout options of the point of sale for the receipt (or the basic receipt, the gift
 * receipt without prices). False: the standard receipt.
 */
export function omReceiptOptions(config, basic = false) {
    return (basic && config?._om_gift_receipt) || config?._om_receipt || false;
}

function sortedLines(order) {
    // same order as the lines of the receipt (OrderDisplay.comboSortedLines)
    return order.lines.reduce((acc, line) => {
        if (line.combo_line_ids?.length > 0) {
            acc.push(line, ...line.combo_line_ids);
        } else if (!line.combo_parent_id) {
            acc.push(line);
        }
        return acc;
    }, []);
}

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
 * Values of the receipt layout for an order, read by the receipt templates (`omr`).
 * The same function runs in the point of sale and in the preview of the designer, so the screen,
 * the printed ticket, the emailed receipt and the preview show the same receipt.
 * Returns false when the point of sale prints the standard receipt.
 */
export function omReceiptValues(order, basic = false) {
    const config = order?.config;
    const options = omReceiptOptions(config, basic);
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
    const company = order.company;
    const currencyId = order.currency.id;
    const fmt = (amount) => formatCurrency(amount, currencyId);
    omr.basic = Boolean(basic || options.hide_prices);
    omr.company_name = company?.name || false;

    // header and order info
    omr.hide_ticket = options.info_style !== "standard";
    omr.hide_ref = !options.show_order_ref;
    omr.hide_date = !options.show_date;
    omr.hide_cashier = !options.show_cashier || options.info_style !== "standard";
    omr.hide_tracking = options.info_style !== "standard" && !options.big_order_number;
    omr.hide_stock_table = !options.show_table || options.info_style !== "standard";
    omr.hide_customer = !options.show_customer;
    omr.hide_customer_address = !options.show_customer_address;
    omr.hide_order_note = !options.show_order_note;
    omr.hide_company = options.company_position === "hidden";
    const reference = order.pos_reference || "";
    const parts = reference.split("-");
    omr.ref_no = reference;
    omr.store_no = String(config.id);
    omr.till_no = parts.length > 2 ? parts[1] : "";
    omr.trans_no = parts[parts.length - 1];
    omr.tracking_no = order.tracking_number || "";
    omr.cashier = options.show_cashier ? order.getCashierName() || "" : "";
    omr.date = order.date_order ? order.formatDateOrTime("date_order") : "";
    const table = order.table_id || order.self_ordering_table_id;
    omr.table_name = (options.show_table && table?.table_number) || false;
    omr.guests = order.customer_count || false;
    const date = order.date_order;
    omr.date_weekday =
        date && date.setLocale
            ? date.setLocale((omr.lang1 || "en_US").replace("_", "-")).toFormat("yyyy/MM/dd(ccc) HH:mm")
            : "";

    // lines
    omr.designed_lines = options.lines_style !== "standard";
    omr.hide_line_note = !options.show_line_note;
    omr.qty_after = options.qty_position === "after";
    omr.qty_x_price = options.show_unit_price && options.unit_price_format === "qty_x_price";
    omr.hide_unit_price = !options.show_unit_price || options.unit_price_format !== "standard";
    const strip = options.amount_symbol === "totals";
    const symbol = order.currency?.symbol || "";
    const unstrip = (text) => (strip && symbol ? text.replace(symbol, "").trim() : text);
    omr.line_info = {};
    omr.lines = sortedLines(order).map((line) => {
        let name = line.full_product_name || "";
        let attributes = false;
        if (options.line_indent) {
            const display = line.orderDisplayProductName;
            if (display.attributeString) {
                name = display.name || name;
                attributes = display.attributeString;
            }
        }
        const code = line.product_id?.default_code;
        if (options.show_internal_ref && code) {
            name = `[${code}] ${name}`;
        }
        const qtyText = line.getQuantityStr().qtyStr;
        // the unit of the line as the POS gives it, so that a unit other than the product's is shown
        const uom = (line.getUnit?.() || line.product_id?.uom_id)?.name || "";
        const showUom = Boolean(uom);
        const info = {
            uuid: line.uuid,
            name,
            attributes,
            combo_child: Boolean(line.combo_parent_id),
            discount: options.show_line_discount && !omr.basic && !line.combo_parent_id && line.discount
                ? line.getDiscountStr()
                : false,
            note: (options.show_line_note && line.customer_note) || false,
            qty_text: qtyText,
            om_qty: showUom ? `${qtyText} ${uom}` : qtyText,
            om_price: showUom
                ? `${unstrip(line.currencyDisplayPriceUnit)} / ${uom}`
                : unstrip(line.currencyDisplayPriceUnit),
            om_total: unstrip(line.currencyDisplayPrice || ""),
            qty_price: showUom ? `${qtyText} x ${line.currencyDisplayPriceUnit} / ${uom}` : `${qtyText} x ${line.currencyDisplayPriceUnit}`,
        };
        omr.line_info[line.uuid] = info;
        return info;
    });

    // totals and payments
    omr.designed_totals = options.totals_style !== "standard";
    const taxDetails = order.prices.taxDetails;
    omr.taxes = [];
    if (taxDetails?.has_tax_groups) {
        for (const subtotal of taxDetails.subtotals) {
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
    omr.subtotal = fmt(order.priceExcl);
    omr.tax_amount = fmt(taxDetails?.tax_amount_currency || 0);
    omr.total = order.currencyDisplayPriceIncl;
    omr.rounding = (options.show_rounding && order.appliedRounding && fmt(order.appliedRounding)) || false;
    omr.to_pay = (order.appliedRounding && fmt(order.roundedPriceIncl)) || false;
    omr.hide_rounding = !options.show_rounding || omr.designed_totals;
    omr.hide_payments = !options.show_payments || omr.designed_totals;
    omr.hide_change = !options.show_change || omr.designed_totals;
    omr.change = (options.show_change && order.showChange && fmt(order.change)) || false;
    const discount = order.getTotalDiscount();
    omr.savings = (options.show_savings && discount && fmt(Math.abs(discount))) || false;
    omr.item_count = false;
    if (options.show_item_count) {
        const count = order.lines
            .filter((line) => !line.combo_parent_id)
            .reduce((sum, line) => sum + line.qty, 0);
        omr.item_count = Number.isInteger(count) ? String(count) : String(Math.round(count * 1000) / 1000);
    }
    const payments = order.payment_ids.filter((payment) => !payment.is_change);
    omr.payments = payments.map((payment, index) => {
        const card = payment.card_no || "";
        return {
            index,
            name: payment.payment_method_id?.name || "",
            amount: fmt(payment.getAmount()),
            card: options.payment_style === "card" && card ? `**** ${card.slice(-4)}` : false,
            card_label: payment.card_brand || omr.l1.card,
        };
    });
    omr.tendered = fmt(payments.reduce((sum, payment) => sum + payment.getAmount(), 0));

    // QR code, invoice request and barcode
    const baseUrl = config._base_url || "";
    const invoiceUrl = `${baseUrl}/pos/ticket/validate?access_token=${order.access_token}`;
    let qrValue = false;
    if (options.qr_mode === "invoice" && order.finalized) {
        qrValue = invoiceUrl;
    } else if (options.qr_mode === "portal") {
        qrValue = `${baseUrl}/my`;
    } else if (options.qr_mode === "url" || options.qr_mode === "text") {
        qrValue = options.qr_value || false;
    }
    const selfInvoicing = Boolean(company?.point_of_sale_use_ticket_qr_code && order.finalized);
    omr.qr_invoice = Boolean(
        options.invoice_qr === "merge" && qrValue && selfInvoicing && !omr.basic
    );
    if (omr.qr_invoice) {
        qrValue = invoiceUrl;
    }
    omr.qr_image = qrValue ? generateQRCodeDataUrl(qrValue) : false;
    omr.portal_url = `${baseUrl}/pos/ticket`;
    omr.ticket_code = order.ticket_code || "";
    omr.hide_stock_qr =
        options.qr_mode === "invoice" || options.invoice_qr === "hide" || omr.qr_invoice;
    omr.barcode_image = options.show_barcode ? code128SvgDataUri(order.pos_reference) : false;
    omr.barcode_text = order.pos_reference || "";
    omr.footer_website = (options.show_footer_website && company?.website) || false;
    return omr;
}
