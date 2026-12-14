/** @odoo-module */

import { Component, onMounted, onWillUnmount, reactive, useState } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { ErrorBarcodePopup } from "@point_of_sale/app/barcode/error_popup/barcode_error_popup";
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { usePos } from "@point_of_sale/app/store/pos_hook";
import { isTouchUi } from "@om_pos_ui/app/pos_ui_utils";

/**
 * Scan feedback of the Touch & Scan look. The barcode reader of the point of sale
 * still does all the work; this only listens to its results:
 * - a product (or weight, price, quantity, GS1) barcode that adds or changes a
 *   line raises the "last scanned" banner and flashes the line in the cart;
 * - an unknown barcode raises an error banner and an error tone, instead of the
 *   blocking popup of the point of sale.
 */
export const omScanBus = new EventTarget();
/** The line flashed in the cart after a scan, read by the cart when it renders. */
export const omScanFlash = reactive({ uuid: null });
const flash = omScanFlash;

function notify(type, detail) {
    omScanBus.dispatchEvent(new CustomEvent(type, { detail }));
}

let audioContext = null;
export function playErrorTone() {
    try {
        audioContext ||= new (window.AudioContext || window.webkitAudioContext)();
        const start = audioContext.currentTime;
        for (const [offset, frequency] of [
            [0, 330],
            [0.16, 220],
        ]) {
            const oscillator = audioContext.createOscillator();
            const gain = audioContext.createGain();
            oscillator.type = "square";
            oscillator.frequency.value = frequency;
            gain.gain.setValueAtTime(0.0001, start + offset);
            gain.gain.exponentialRampToValueAtTime(0.12, start + offset + 0.02);
            gain.gain.exponentialRampToValueAtTime(0.0001, start + offset + 0.14);
            oscillator.connect(gain).connect(audioContext.destination);
            oscillator.start(start + offset);
            oscillator.stop(start + offset + 0.15);
        }
    } catch {
        // No audio on this device: the banner is enough.
    }
}

function lineSnapshot(order) {
    const line = order?.get_selected_orderline();
    return { count: order?.get_orderlines().length || 0, uuid: line?.uuid, qty: line?.get_quantity() };
}

/**
 * The popup service, but an unknown barcode raises the error banner and tone
 * instead of the blocking popup, so the cashier can scan on.
 */
function scanPopup(popup, config) {
    return Object.assign(Object.create(popup), {
        add(component, props) {
            if (component === ErrorBarcodePopup && isTouchUi(config)) {
                notify("error", { code: props?.code || "" });
                return Promise.resolve({ confirmed: false, payload: null });
            }
            return popup.add(...arguments);
        },
    });
}

async function withFeedback(screen, superCall) {
    if (!isTouchUi(screen.pos.config)) {
        return superCall();
    }
    const order = screen.pos.get_order();
    const before = lineSnapshot(order);
    try {
        return await superCall();
    } finally {
        const current = screen.pos.get_order();
        const line = current?.get_selected_orderline();
        const after = lineSnapshot(current);
        if (
            line &&
            current === order &&
            (after.uuid !== before.uuid || after.qty !== before.qty || after.count !== before.count)
        ) {
            const product = line.get_product();
            notify("scanned", {
                uuid: line.uuid,
                name: line.get_full_product_name?.() || product?.display_name || "",
                attributes: "",
                qty: screen.env.utils.formatProductQty(line.get_quantity(), false),
                unit: line.get_unit()?.name || "",
                toWeight: Boolean(product?.to_weight),
                price: screen.env.utils.formatCurrency(line.get_display_price()),
                image: product ? `/web/image/product.product/${product.id}/image_128` : "",
            });
        }
    }
}

patch(ProductScreen.prototype, {
    setup() {
        super.setup(...arguments);
        // Unknown barcodes of the product screen and of the barcode reader.
        this.popup = scanPopup(this.popup, this.pos.config);
        const reader = this.env.services.barcode_reader;
        if (reader && isTouchUi(this.pos.config)) {
            const stockPopup = reader.popup;
            onMounted(() => {
                reader.popup = scanPopup(stockPopup, this.pos.config);
            });
            onWillUnmount(() => {
                reader.popup = stockPopup;
            });
        }
    },
    async _barcodeProductAction(code) {
        return withFeedback(this, () => super._barcodeProductAction(code));
    },
    async _barcodeGS1Action(parsedResults) {
        return withFeedback(this, () => super._barcodeGS1Action(parsedResults));
    },
});

const BANNER_MS = 4500;
const ERROR_MS = 6000;

export class OmScanBanner extends Component {
    static template = "om_pos_ui.ScanBanner";

    setup() {
        this.pos = usePos();
        this.state = useState({ kind: null, item: null, code: "", key: 0 });
        this.timer = null;
        const onScanned = (ev) => this.show("scanned", ev.detail, BANNER_MS);
        const onError = (ev) => {
            playErrorTone();
            this.show("error", ev.detail, ERROR_MS);
        };
        omScanBus.addEventListener("scanned", onScanned);
        omScanBus.addEventListener("error", onError);
        onWillUnmount(() => {
            clearTimeout(this.timer);
            clearTimeout(this.flashTimer);
            flash.uuid = null;
            omScanBus.removeEventListener("scanned", onScanned);
            omScanBus.removeEventListener("error", onError);
        });
    }

    show(kind, detail, delay) {
        clearTimeout(this.timer);
        this.state.kind = kind;
        this.state.item = kind === "scanned" ? detail : null;
        this.state.code = detail.code || "";
        this.state.key++;
        if (kind === "scanned") {
            this.flashLine(detail.uuid);
        }
        this.timer = setTimeout(() => this.close(), delay);
    }

    close() {
        clearTimeout(this.timer);
        this.state.kind = null;
    }

    flashLine(uuid) {
        clearTimeout(this.flashTimer);
        // Off, then on again: the animation restarts when the same line is scanned twice.
        flash.uuid = null;
        this.flashTimer = setTimeout(() => {
            flash.uuid = uuid;
            document
                .querySelector(".order-container .orderline.selected")
                ?.scrollIntoView?.({ block: "nearest" });
            this.flashTimer = setTimeout(() => {
                flash.uuid = null;
            }, 1300);
        }, 30);
    }
}

ProductScreen.components = { ...ProductScreen.components, OmScanBanner };
