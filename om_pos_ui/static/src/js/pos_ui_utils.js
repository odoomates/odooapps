/** @odoo-module */

/**
 * Shared helpers of the Odoo Mates POS UI. The settings live on pos.config and are
 * loaded with the config record, so every helper reads them from `config`.
 */

const { Component } = owl;
const { onMounted, onWillUnmount } = owl.hooks;

const LISTENERS = new WeakMap();

/**
 * A small shared state: an object whose changes re-render the components that
 * use it with `useShared`. The components each get the same object.
 */
export function shared(initial) {
    const listeners = new Set();
    const store = new Proxy(
        { ...initial },
        {
            set(target, key, value) {
                if (target[key] !== value) {
                    target[key] = value;
                    for (const listener of [...listeners]) {
                        listener();
                    }
                }
                return true;
            },
        }
    );
    LISTENERS.set(store, listeners);
    return store;
}

/** Re-render the current component when `store` (made by `shared`) changes. */
export function useShared(store) {
    const component = Component.current;
    const listeners = LISTENERS.get(store);
    const render = () => component.render();
    onMounted(() => listeners.add(render));
    onWillUnmount(() => listeners.delete(render));
    return store;
}

/**
 * Re-render the current component when the current order, its lines or its
 * customer change, and when another order is selected.
 */
export function useOrderWatch() {
    const component = Component.current;
    let order = null;
    const render = () => component.render();
    const unwatch = () => {
        if (order) {
            order.off(null, null, component);
            order.orderlines.off(null, null, component);
            order.paymentlines.off(null, null, component);
        }
        order = null;
    };
    const watch = () => {
        unwatch();
        order = component.env.pos.get_order();
        if (order) {
            order.on("change", render, component);
            order.orderlines.on("change add remove", render, component);
            order.paymentlines.on("change add remove", render, component);
        }
    };
    onMounted(() => {
        component.env.pos.on(
            "change:selectedOrder",
            () => {
                watch();
                render();
            },
            component
        );
        watch();
    });
    onWillUnmount(() => {
        component.env.pos.off("change:selectedOrder", null, component);
        unwatch();
    });
}

/** The selected POS category (0: all). */
export function selectedCategoryId(pos) {
    return pos.get("selectedCategoryId") || 0;
}

export function setSelectedCategoryId(pos, id) {
    pos.set("selectedCategoryId", id);
}

/** The looks built on Touch & Scan: same touch sizes and scan feedback, own layout. */
export const DASH_STYLES = ["dashboard", "clean", "elegant", "bigtouch", "restaurant"];

/** The look of the config; Restaurant needs a restaurant point of sale, else Retail Dashboard. */
export function uiStyle(config) {
    const style = config?.om_ui_style || "touch";
    if (style === "restaurant" && !config.module_pos_restaurant) {
        return "dashboard";
    }
    return style;
}

/** True for the Odoo Mates looks, false for the Odoo standard screens. */
export function isModernUi(config) {
    return Boolean(config) && uiStyle(config) !== "stock";
}

/** Touch & Scan and the looks built on it. */
export function isTouchUi(config) {
    return Boolean(config) && (uiStyle(config) === "touch" || DASH_STYLES.includes(uiStyle(config)));
}

/** Retail Dashboard, Clean Retail, Dark Elegant, Big Touch and Restaurant. */
export function isDashUi(config) {
    return Boolean(config) && DASH_STYLES.includes(uiStyle(config));
}

/**
 * The Chrome component of the point of sale, set when it is created: the screen
 * shown now is read from it.
 */
export const omChrome = { current: null };

/** Name of the screen shown now ("ProductScreen", "PaymentScreen", ...). */
export function currentScreen() {
    return omChrome.current?.mainScreen?.name || "";
}

/** Name of the temporary screen shown now (customer list, login screen...), or "". */
export function currentTempScreen() {
    const temp = omChrome.current?.tempScreen;
    return temp?.isShown ? temp.name || "" : "";
}

/** A quantity without trailing zeros ("2", "1.5"). */
export function formatQty(pos, qty) {
    const text = pos.formatProductQty(qty);
    if (!pos.dp?.["Product Unit of Measure"]) {
        return text;
    }
    // the decimals are the last group: drop their trailing zeros
    return text.replace(/([.,]\d*?)0+$/, "$1").replace(/[.,]$/, "");
}

/** Image URL of a product, or "" when it has none. */
export function productImageUrl(product) {
    return product?.om_has_image
        ? `/web/image?model=product.product&field=image_128&id=${product.id}&write_date=${product.write_date}&unique=1`
        : "";
}

/** Favourite products: the star of the product form. */
export function isFavorite(product) {
    return product?.priority === "1";
}

/** Storable products, whose quantity on hand the cards can show. */
export function isStorable(product) {
    return product?.type === "product";
}

export function uiOption(config, name) {
    return isModernUi(config) && Boolean(config[name]);
}

/**
 * Bank notes (and the largest coins) of the most used currencies. The quick cash
 * buttons propose the next amounts a customer is likely to hand over.
 */
export const CASH_NOTES = {
    AED: [5, 10, 20, 50, 100, 200, 500, 1000],
    ARS: [100, 200, 500, 1000, 2000, 10000],
    AUD: [5, 10, 20, 50, 100],
    BDT: [10, 20, 50, 100, 200, 500, 1000],
    BHD: [1, 5, 10, 20],
    BRL: [2, 5, 10, 20, 50, 100, 200],
    CAD: [5, 10, 20, 50, 100],
    CHF: [10, 20, 50, 100, 200, 1000],
    CLP: [1000, 2000, 5000, 10000, 20000],
    CNY: [1, 5, 10, 20, 50, 100],
    COP: [2000, 5000, 10000, 20000, 50000, 100000],
    CZK: [100, 200, 500, 1000, 2000, 5000],
    DKK: [50, 100, 200, 500, 1000],
    EGP: [5, 10, 20, 50, 100, 200],
    EUR: [5, 10, 20, 50, 100, 200],
    GBP: [5, 10, 20, 50],
    GHS: [1, 2, 5, 10, 20, 50, 100, 200],
    HKD: [10, 20, 50, 100, 500, 1000],
    HUF: [500, 1000, 2000, 5000, 10000, 20000],
    IDR: [1000, 2000, 5000, 10000, 20000, 50000, 100000],
    ILS: [20, 50, 100, 200],
    INR: [10, 20, 50, 100, 200, 500],
    JOD: [1, 5, 10, 20, 50],
    JPY: [1000, 2000, 5000, 10000],
    KES: [50, 100, 200, 500, 1000],
    KRW: [1000, 5000, 10000, 50000],
    KWD: [1, 5, 10, 20],
    LKR: [20, 50, 100, 500, 1000, 5000],
    MAD: [20, 50, 100, 200],
    MXN: [20, 50, 100, 200, 500, 1000],
    MYR: [1, 5, 10, 20, 50, 100],
    NGN: [100, 200, 500, 1000],
    NOK: [50, 100, 200, 500, 1000],
    NZD: [5, 10, 20, 50, 100],
    OMR: [1, 5, 10, 20, 50],
    PEN: [10, 20, 50, 100, 200],
    PHP: [20, 50, 100, 200, 500, 1000],
    PKR: [10, 20, 50, 100, 500, 1000, 5000],
    PLN: [10, 20, 50, 100, 200, 500],
    QAR: [1, 5, 10, 50, 100, 500],
    RON: [1, 5, 10, 50, 100, 200, 500],
    SAR: [5, 10, 50, 100, 200, 500],
    SEK: [20, 50, 100, 200, 500, 1000],
    SGD: [2, 5, 10, 50, 100],
    THB: [20, 50, 100, 500, 1000],
    TND: [10, 20, 50],
    TRY: [5, 10, 20, 50, 100, 200],
    TWD: [100, 200, 500, 1000, 2000],
    TZS: [500, 1000, 2000, 5000, 10000],
    UGX: [1000, 2000, 5000, 10000, 20000, 50000],
    USD: [1, 5, 10, 20, 50, 100],
    VND: [10000, 20000, 50000, 100000, 200000, 500000],
    XAF: [500, 1000, 2000, 5000, 10000],
    XOF: [500, 1000, 2000, 5000, 10000],
    ZAR: [10, 20, 50, 100, 200],
};

/**
 * Generic notes for a currency missing from the table: 1, 2 and 5 times the
 * powers of ten around the amount.
 */
export function genericNotes(amount) {
    const magnitude = Math.floor(Math.log10(Math.max(Math.abs(amount), 1)));
    const notes = [];
    for (let power = Math.max(magnitude - 1, 0); power <= magnitude + 1; power++) {
        for (const factor of [1, 2, 5]) {
            notes.push(factor * 10 ** power);
        }
    }
    return notes;
}

/**
 * The amounts a cashier is likely to receive for `amount`: each note, and the
 * amount rounded up to each note, above the amount. Smallest first.
 */
export function suggestCashAmounts(amount, currencyName, limit = 4) {
    if (!(amount > 0)) {
        return [];
    }
    const notes = CASH_NOTES[currencyName] || genericNotes(amount);
    const candidates = new Set();
    for (const note of notes) {
        const rounded = Math.ceil(amount / note) * note;
        if (rounded > amount + 1e-9) {
            candidates.add(rounded);
        }
        if (note > amount) {
            candidates.add(note);
        }
    }
    return [...candidates].sort((a, b) => a - b).slice(0, limit);
}
