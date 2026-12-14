import { Component, onWillUnmount, reactive, useState } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { BarcodeReader } from "@point_of_sale/app/services/barcode_reader_service";
import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { usePos } from "@point_of_sale/app/hooks/pos_hook";
import { Orderline } from "@point_of_sale/app/components/orderline/orderline";
import { isTouchUi } from "@om_pos_ui/app/pos_ui_utils";

/**
 * Scan feedback of the Touch & Scan look. The barcode reader of the point of sale
 * still does all the work; this only listens to its results:
 * - a product (or weight, price, quantity, GS1) barcode that adds or changes a
 *   line raises the "last scanned" banner and flashes the line in the cart;
 * - an unknown barcode raises an error banner and an error tone.
 */
export const omScanBus = new EventTarget();
/** The line flashed in the cart after a scan, read by the order lines when they render. */
const flash = reactive({ uuid: null });

patch(Orderline.prototype, {
    setup() {
        super.setup(...arguments);
        this.omFlash = useState(flash);
    },
    get lineContainerClasses() {
        const classes = super.lineContainerClasses;
        if (this.omFlash.uuid && this.omFlash.uuid === this.line?.uuid) {
            classes["om-flash"] = true;
        }
        return classes;
    },
});
let handlerDepth = 0;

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

patch(BarcodeReader.prototype, {
    showNotFoundNotification(code) {
        super.showNotFoundNotification(...arguments);
        // The product screen handlers already play the error sound of the POS.
        notify("error", { code: code?.code || "", withSound: handlerDepth === 0 });
    },
});

function lineSnapshot(order) {
    const line = order?.getSelectedOrderline();
    return { count: order?.lines?.length || 0, uuid: line?.uuid, qty: line?.qty };
}

async function withFeedback(screen, superCall) {
    if (!isTouchUi(screen.pos.config)) {
        return superCall();
    }
    const order = screen.pos.getOrder();
    const before = lineSnapshot(order);
    handlerDepth++;
    try {
        return await superCall();
    } finally {
        handlerDepth--;
        const current = screen.pos.getOrder();
        const line = current?.getSelectedOrderline();
        const after = lineSnapshot(current);
        if (
            line &&
            current === order &&
            (after.uuid !== before.uuid || after.qty !== before.qty || after.count !== before.count)
        ) {
            const product = line.product_id;
            notify("scanned", {
                uuid: line.uuid,
                name: line.orderDisplayProductName?.name || product?.display_name || "",
                attributes: line.orderDisplayProductName?.attributeString || "",
                qty: screen.env.utils.formatProductQty(line.qty, false),
                unit: product?.uom_id?.name || "",
                toWeight: Boolean(product?.to_weight),
                price: line.currencyDisplayPrice || "",
                image: product ? `/web/image/product.product/${product.id}/image_128` : "",
            });
        }
    }
}

patch(ProductScreen.prototype, {
    async _barcodeProductAction(code) {
        return withFeedback(this, () => super._barcodeProductAction(code));
    },
    async _barcodeGS1Action(parsedResults) {
        return withFeedback(this, () => super._barcodeGS1Action(parsedResults));
    },
    async _barcodePartnerAction(code) {
        if (!isTouchUi(this.pos.config)) {
            return super._barcodePartnerAction(code);
        }
        handlerDepth++;
        try {
            return await super._barcodePartnerAction(code);
        } finally {
            handlerDepth--;
        }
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
            if (ev.detail.withSound) {
                playErrorTone();
            }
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
