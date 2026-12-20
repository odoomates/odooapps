import { markup } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { formatCurrency } from "@web/core/currency";
import { localization } from "@web/core/l10n/localization";
import { generateQRCodeDataUrl } from "@point_of_sale/utils";
import { PosTicketPrinterPlugin } from "@point_of_sale/app/plugins/pos_ticket_printer_plugin";
import { code128SvgDataUri } from "./code128";

const HTML_OPTIONS = [
    "header_text",
    "footer_text",
    "return_policy",
    "header_text_2",
    "footer_text_2",
    "return_policy_2",
    "css",
];

/**
 * Applies the receipt layout of the point of sale to the receipt data.
 * Mirror of pos.order._om_receipt_apply_layout in Python, so that the screen, the printed
 * ticket, the email and the backend reprint show the same receipt.
 */
export function omApplyReceiptLayout(data, options, order, config) {
    const omr = { ...options };
    for (const key of HTML_OPTIONS) {
        omr[key] = options[key] ? markup(options[key]) : false;
    }
    if (options.hide_prices) {
        data.conditions = { ...data.conditions, basic_receipt: true };
    }
    let direction = options.text_direction;
    if (direction === "auto") {
        direction = options.rtl_lang1 ? "rtl" : "ltr";
    }
    omr.rtl = direction === "rtl";
    const extra = (data.extra_data = { ...data.extra_data });
    const prices = (extra.prices = { ...extra.prices });
    if (!options.show_cashier) {
        extra.cashier_name = "";
    }
    if (!options.show_table && extra.table_name) {
        extra.table_name = false;
    }
    if (!options.show_order_note) {
        data.order = { ...data.order, general_customer_note: false };
    }
    if (!options.show_rounding) {
        prices.rounding_amount = false;
    }
    if (!options.show_change) {
        extra.change_amount = false;
    }

    const orderLines = new Map(order.lines.map((line) => [line.id, line]));
    data.lines = data.lines.map((lineData) => {
        const result = { ...lineData, product_data: { ...lineData.product_data } };
        if (!options.show_line_note) {
            result.customer_note = false;
        }
        if (!options.show_line_discount) {
            result.discount = 0;
        }
        let name = result.product_data.display_name || "";
        const line = orderLines.get(lineData.id);
        if (options.line_indent && line) {
            const attributes = (line.attribute_value_ids || []).map((value) => value.name).join(", ");
            const suffix = ` (${attributes})`;
            if (attributes && name.endsWith(suffix)) {
                name = name.slice(0, -suffix.length);
                result.om_attributes = attributes;
            }
        }
        if (options.show_internal_ref && result.product_data.default_code) {
            name = `[${result.product_data.default_code}] ${name}`;
        }
        result.product_data.display_name = name;
        return result;
    });

    const discount = order.getTotalDiscount();
    omr.savings =
        options.show_savings && discount
            ? formatCurrency(Math.abs(discount), config.currency_id.id)
            : false;

    const baseUrl = config._base_url || "";
    let qrValue = false;
    if (options.qr_mode === "invoice" && order.finalized) {
        qrValue = `${baseUrl}/pos/ticket?order_uuid=${order.uuid}`;
    } else if (options.qr_mode === "portal") {
        qrValue = `${baseUrl}/my`;
    } else if (options.qr_mode === "url" || options.qr_mode === "text") {
        qrValue = options.qr_value || false;
    }
    omr.qr_image = qrValue ? generateQRCodeDataUrl(qrValue) : false;
    const conditions = data.conditions;
    omr.qr_invoice = Boolean(
        options.invoice_qr === "merge" &&
            omr.qr_image &&
            conditions.use_self_invoicing &&
            data.order.state !== "draft" &&
            !conditions.basic_receipt
    );
    if (omr.qr_invoice) {
        omr.qr_image =
            data.image.invoice_qr_code || generateQRCodeDataUrl(data.extra_data.self_invoicing_url);
    }
    omr.barcode_image = options.show_barcode ? code128SvgDataUri(order.pos_reference) : false;
    omr.company_name = config.company_id?.name || false;
    for (const tax of data.extra_data.prices?.taxes || []) {
        tax.om_word = omTaxWord(omr, tax.name);
    }
    omApplyReceiptDesign(data, omr, order, config);
    data.om_receipt = omr;
    return data;
}

/**
 * Second-language word of a tax line. The tax group name is data, often already holding the word
 * "Tax" in one of the two languages: the word of the other language is printed beside it, never
 * the same word twice. Mirror of _om_tax_word in Python.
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
 * Values of the designed blocks. Mirror of pos.order._om_receipt_apply_design in Python.
 */
export function omApplyReceiptDesign(data, omr, order, config) {
    const extra = data.extra_data;
    if (!omr.show_item_count) {
        extra.total_item_count = false;
    }
    const reference = order.pos_reference || "";
    const parts = reference.split("-");
    omr.ref_no = reference;
    omr.store_no = String(config.id);
    omr.till_no = parts.length > 2 ? parts[1] : "";
    omr.trans_no = parts[parts.length - 1];
    omr.tracking_no = data.order.tracking_number || "";
    omr.table_name = extra.table_name || false;
    omr.guests = data.order.customer_count || false;
    if (omr.info_style !== "standard" && extra.table_name) {
        extra.table_name = false;
    }
    const date = order.date_order;
    omr.date_weekday =
        date && date.setLocale
            ? date.setLocale((omr.lang1 || "en_US").replace("_", "-")).toFormat("yyyy/MM/dd(ccc) HH:mm")
            : "";
    const symbol = order.currency?.symbol || config.currency_id?.symbol || "";
    const strip = omr.amount_symbol === "totals";
    const decimalPoint = localization.decimalPoint || ".";
    data.lines = data.lines.map((lineData) => {
        const qty = lineData.qty;
        let qtyText = Number.isInteger(qty) ? String(qty) : qty.toFixed(3).replace(/0+$/, "").replace(/\.$/, "");
        qtyText = qtyText.replace(".", decimalPoint);
        // the unit of the line as the POS gives it, so that a unit other than the product's is shown
        const orderLine = order.lines?.find((line) => line.uuid === lineData.uuid);
        const uom = orderLine?.getUnit?.()?.name || lineData.product_uom_name || "";
        let price = lineData.unit_price || "";
        let total = lineData.price_subtotal_incl || "";
        if (strip) {
            price = price.replace(symbol, "").trim();
            total = total.replace(symbol, "").trim();
        }
        return {
            ...lineData,
            om_qty: uom ? `${qtyText} ${uom}` : qtyText,
            om_price: uom ? `${price} / ${uom}` : price,
            om_total: total,
        };
    });
    data.payments = data.payments.map((payment) => {
        const card = payment.card_no || "";
        return {
            ...payment,
            om_card: omr.payment_style === "card" && card ? `**** ${card.slice(-4)}` : false,
            om_card_label: payment.card_brand || omr.l1.card,
        };
    });
    const paid = order.payment_ids
        .filter((payment) => !payment.is_change)
        .reduce((sum, payment) => sum + payment.amount, 0);
    omr.tendered = formatCurrency(paid, config.currency_id.id);
}

patch(PosTicketPrinterPlugin.prototype, {
    getOrderReceiptData(order, { basic = false } = {}) {
        const data = super.getOrderReceiptData(...arguments);
        const options = (basic && this.config?._om_gift_receipt) || this.config?._om_receipt;
        if (options && options.stock_receipt) {
            data.om_no_powered_by = true;
        } else if (options && order) {
            omApplyReceiptLayout(data, options, order, this.config);
        }
        return data;
    },
});
