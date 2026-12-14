import { _t } from "@web/core/l10n/translation";
import { currencies, formatCurrency } from "@web/core/currency";
import { deserializeDate, deserializeDateTime } from "@web/core/l10n/dates";
import { localization } from "@web/core/l10n/localization";
import { formatFloat, roundPrecision } from "@web/core/utils/numbers";
import { imageUrl } from "@web/core/utils/urls";

const { DateTime } = luxon;

function invertMethod(method) {
    return { UP: "DOWN", DOWN: "UP", "HALF-UP": "HALF-DOWN", "HALF-DOWN": "HALF-UP" }[method] || method;
}

/** Rounding helpers of a currency or a cash rounding (point_of_sale/app/utils/numbers.js). */
function numbers(precision, method = "HALF-UP") {
    return {
        round: (amount) => roundPrecision(amount, precision, method),
        isZero(amount) {
            return roundPrecision(amount, precision, method) === 0;
        },
        asymmetricRound: (amount) =>
            roundPrecision(amount, precision, amount < 0 ? invertMethod(method) : method),
    };
}

/**
 * An order with the members the receipt components of the point of sale read, built from the values
 * sent by the server (pos.order._om_receipt_preview_data). The getters mirror the order models of the
 * point of sale (pos_order.js, pos_order_line.js and their accounting parts), so the receipt components
 * render the preview the way they render the receipt of the order in the point of sale.
 */
export function makeReceiptOrder(data, { options = false, giftOptions = false } = {}) {
    const currency = {
        id: data.currency_id,
        symbol: currencies[data.currency_id]?.symbol || "",
        ...numbers(data.currency_rounding),
    };
    const company = {
        ...data.company,
        state_id: data.company.state_code ? { code: data.company.state_code } : false,
        country_id: { vat_label: data.company.vat_label },
    };
    const rawConfig = data.config;
    const config = {
        ...rawConfig,
        company_id: company,
        currency_id: currency,
        rounding_method: rawConfig.rounding_method
            ? numbers(rawConfig.rounding_method.rounding, rawConfig.rounding_method.rounding_method)
            : false,
        hasCashRounding: rawConfig.cash_rounding && rawConfig.only_round_cash_method,
        hasGlobalRounding: rawConfig.cash_rounding && !rawConfig.only_round_cash_method,
        displayTrackingNumber: rawConfig.module_pos_restaurant,
        displayBigTrackingNumber: false,
        receiptLogoUrl: imageUrl("res.company", company.id, "logo", { width: 256, height: 256 }),
        _om_receipt: options,
        _om_gift_receipt: giftOptions,
    };
    const taxDetails = data.tax_totals;
    const sign = taxDetails.order_sign;
    const isTotal = rawConfig.iface_tax_included === "total";

    const order = {
        id: data.id,
        uuid: data.uuid,
        state: data.state,
        pos_reference: data.pos_reference,
        tracking_number: data.tracking_number,
        ticket_code: data.ticket_code,
        access_token: data.access_token,
        general_customer_note: data.general_customer_note,
        internal_note: data.internal_note,
        customer_count: data.customer_count,
        date_order: deserializeDateTime(data.date_order),
        shipping_date: data.shipping_date ? deserializeDate(data.shipping_date) : false,
        preset_time: data.preset_time ? deserializeDateTime(data.preset_time) : false,
        preset_id: data.preset,
        partner_id: data.partner,
        table_id: data.table_number ? { table_number: data.table_number } : false,
        self_ordering_table_id: false,
        config,
        config_id: config,
        company,
        currency,
        prices: { taxDetails },
        get finalized() {
            return this.state !== "draft";
        },
        getCashierName() {
            return data.cashier?.split(" ").at(0);
        },
        formatDateOrTime(field, type = "datetime") {
            if (type === "date") {
                return this[field].toLocaleString(DateTime.DATE_SHORT);
            }
            return this[field].toLocaleString(DateTime.DATETIME_SHORT);
        },
        get presetDateTime() {
            return this.preset_time?.isValid
                ? this.preset_time.hasSame(this.date_order, "day")
                    ? this.preset_time.toFormat(localization.timeFormat)
                    : this.preset_time.toFormat(`${localization.dateFormat} ${localization.timeFormat}`)
                : false;
        },
        get priceIncl() {
            return taxDetails.total_amount_no_rounding;
        },
        get roundedPriceIncl() {
            return taxDetails.total_amount_currency;
        },
        get priceExcl() {
            return taxDetails.base_amount;
        },
        get currencyDisplayPriceIncl() {
            return formatCurrency(this.priceIncl, currency.id);
        },
        get totalDue() {
            return config.hasCashRounding
                ? currency.round(taxDetails.total_amount_no_rounding)
                : currency.round(taxDetails.total_amount);
        },
        get amountPaid() {
            return currency.round(
                this.payment_ids
                    .filter((payment) => !payment.is_change)
                    .reduce((sum, payment) => sum + payment.getAmount(), 0)
            );
        },
        get orderIsRounded() {
            const cash = this.payment_ids.some((payment) => payment.payment_method_id.is_cash_count);
            return config.hasGlobalRounding || (cash && config.hasCashRounding);
        },
        get appliedRounding() {
            const total = taxDetails.total_amount_no_rounding;
            const remaining = currency.round(total - this.amountPaid);
            const signedRemaining = total < 0 ? -remaining : remaining;
            const isDone =
                this.orderIsRounded &&
                (signedRemaining <= 0 || config.rounding_method.asymmetricRound(signedRemaining) === 0);
            if (!isDone) {
                return 0;
            }
            const roundedRemaining = config.rounding_method.asymmetricRound(signedRemaining);
            const diff = total < 0 ? signedRemaining - roundedRemaining : roundedRemaining - signedRemaining;
            return currency.round(diff);
        },
        get change() {
            const isNegative = this.totalDue < 0;
            const roundingSanitizer = this.orderIsRounded ? this.appliedRounding : 0;
            const remaining = this.totalDue - this.amountPaid;
            if ((isNegative && remaining <= 0) || (!isNegative && remaining >= 0)) {
                return 0;
            }
            const total =
                Math.abs(this.priceIncl) -
                Math.abs(this.amountPaid) +
                (isNegative ? -roundingSanitizer : roundingSanitizer);
            const amount = isNegative ? -currency.round(total) : currency.round(total);
            return config.cash_rounding ? config.rounding_method.asymmetricRound(amount) : amount;
        },
        get showChange() {
            return !currency.isZero(this.change) && this.finalized;
        },
        getTotalDiscount() {
            return currency.round(this.lines.reduce((sum, line) => sum + line.discount_amount, 0));
        },
    };

    const lines = data.lines.map((raw) => ({
        id: raw.id,
        uuid: raw.uuid,
        order_id: order,
        full_product_name: raw.full_product_name,
        customer_note: raw.customer_note,
        note: raw.note,
        discount: raw.discount,
        qty: raw.qty,
        price_type: "original",
        discount_amount: raw.discount_amount,
        currency,
        config,
        product_id: {
            name: raw.product_name,
            default_code: raw.default_code,
            tracking: raw.tracking,
            uom_id: { name: raw.uom_name, rounding: raw.uom_rounding },
            getImageUrl: () => false,
        },
        orderDisplayProductName: { name: raw.product_name, attributeString: raw.attribute_string },
        taxGroupLabels: raw.tax_labels,
        getDisplayClasses: () => ({}),
        isSelected: () => false,
        getDiscount() {
            return this.discount || 0;
        },
        getDiscountStr() {
            return this.discount ? this.discount.toString() : "";
        },
        getQuantity() {
            return this.qty;
        },
        getQuantityStr() {
            let unitPart = "";
            let decimalPart = "";
            const decimalPoint = localization.decimalPoint;
            if (raw.uom_rounding) {
                if (this.qty % 1 === 0) {
                    unitPart = this.qty.toFixed(0);
                } else {
                    const formatted = formatFloat(this.qty, { digits: [69, raw.qty_digits] });
                    const parts = formatted.split(decimalPoint);
                    unitPart = parts[0];
                    decimalPart = parts[1] || "";
                }
            } else {
                unitPart = this.qty.toFixed(0);
            }
            return {
                qtyStr: unitPart + (decimalPart ? decimalPoint + decimalPart : ""),
                unitPart,
                decimalPoint,
                decimalPart,
            };
        },
        get priceIncl() {
            return currency.round(raw.total_included * sign);
        },
        get priceExcl() {
            return currency.round(raw.total_excluded * sign);
        },
        get displayPrice() {
            return !this.combo_line_ids.length
                ? isTotal
                    ? this.priceIncl
                    : this.priceExcl
                : this.combo_line_ids.reduce(
                      (total, child) => total + (isTotal ? child.priceIncl : child.priceExcl),
                      0
                  );
        },
        get displayPriceNoDiscount() {
            const own = (line) =>
                currency.round(
                    (isTotal ? line._raw.no_discount_total_included : line._raw.no_discount_total_excluded) *
                        sign
                );
            return !this.combo_line_ids.length
                ? own(this)
                : this.combo_line_ids.reduce((total, child) => total + own(child), 0);
        },
        get currencyDisplayPrice() {
            if (this.combo_parent_id) {
                return "";
            }
            if (this.getDiscount() === 100) {
                return _t("Free");
            }
            return formatCurrency(this.displayPrice, currency.id);
        },
        get currencyDisplayPriceUnit() {
            return formatCurrency(isTotal ? raw.unit_total_included : raw.unit_total_excluded, currency.id);
        },
        get packLotLines() {
            return raw.lots.map((lot) => `${raw.tracking == "lot" ? "Lot Number" : "SN"} ${lot}`);
        },
        _raw: raw,
    }));
    const byId = new Map(lines.map((line) => [line.id, line]));
    for (const line of lines) {
        line.combo_parent_id = byId.get(line._raw.combo_parent_id) || false;
        line.combo_line_ids = line._raw.combo_line_ids.map((id) => byId.get(id)).filter(Boolean);
    }
    order.lines = lines;
    order.payment_ids = data.payments.map((raw) => ({
        id: raw.id,
        amount: raw.amount,
        is_change: raw.is_change,
        ticket: raw.ticket,
        card_no: raw.card_no,
        card_brand: raw.card_brand,
        payment_method_id: { name: raw.name, is_cash_count: raw.is_cash_count },
        getAmount() {
            return this.amount || 0;
        },
    }));
    return order;
}
