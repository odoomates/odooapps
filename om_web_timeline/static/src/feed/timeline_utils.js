import { deserializeDate, deserializeDateTime, formatDate } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { formatMonetary } from "@web/views/fields/formatters";

export const TIMELINE_SCALES = ["day", "month", "year"];

/** Badge colours of the usual status values, the others get a colour from their text. */
const STATUS_CLASSES = {
    success: [
        "done", "posted", "paid", "sale", "purchase", "won", "in_payment", "confirmed", "validated",
        "approved", "1_done", "reconciled", "sent_and_paid",
    ],
    danger: ["cancel", "cancelled", "canceled", "refused", "lost", "rejected", "1_canceled", "reversed"],
    secondary: ["draft", "new", "open"],
    warning: ["sent", "to approve", "waiting", "partial", "not_paid", "04_waiting_normal", "02_changes_requested"],
};
const OTHER_CLASSES = ["info", "primary", "warning", "secondary"];

export function badgeClass(value) {
    const text = String(value ?? "").toLowerCase();
    for (const [color, values] of Object.entries(STATUS_CLASSES)) {
        if (values.includes(text)) {
            return `text-bg-${color}`;
        }
    }
    let hash = 0;
    for (const char of text) {
        hash = (hash * 31 + char.charCodeAt(0)) % 997;
    }
    return `text-bg-${OTHER_CLASSES[hash % OTHER_CLASSES.length]}`;
}

/** Local date and time of an event, from a server value of a date or datetime field. */
export function parseEventDate(value, type) {
    if (!value) {
        return null;
    }
    return type === "datetime" ? deserializeDateTime(value) : deserializeDate(value);
}

/** Time of an event shown on its card: the date, with the time for datetime fields. */
export function formatEventDate(date, type) {
    if (!date) {
        return "";
    }
    if (type !== "datetime") {
        return formatDate(date);
    }
    return `${formatDate(date)} ${date.toLocaleString({ hour: "2-digit", minute: "2-digit" })}`;
}

export function periodOf(date, scale) {
    if (!date) {
        return { key: "none", label: _t("No date") };
    }
    if (scale === "year") {
        return { key: date.toFormat("yyyy"), label: date.toFormat("yyyy") };
    }
    if (scale === "day") {
        return {
            key: date.toFormat("yyyy-MM-dd"),
            label: date.toLocaleString({ weekday: "long", day: "numeric", month: "long", year: "numeric" }),
        };
    }
    return { key: date.toFormat("yyyy-MM"), label: date.toLocaleString({ month: "long", year: "numeric" }) };
}

/**
 * Events under the headers of their day, month or year, in the order of the events (newest first).
 *
 * @param {Object[]} events with a ``date`` (luxon DateTime or null)
 * @param {"day"|"month"|"year"} scale
 */
export function groupByPeriod(events, scale) {
    const periods = [];
    let current = null;
    for (const event of events) {
        const period = periodOf(event.date, scale);
        if (!current || current.key !== period.key) {
            current = { ...period, events: [] };
            periods.push(current);
        }
        current.events.push(event);
    }
    return periods;
}

export function formatAmount(amount, currencyId, digits) {
    if (amount === false || amount === null || amount === undefined) {
        return "";
    }
    return formatMonetary(amount, { currencyId: currencyId || undefined, digits });
}
