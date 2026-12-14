/** @odoo-module */

import PosComponent from "point_of_sale.PosComponent";
import Registries from "point_of_sale.Registries";
import { shared } from "@om_pos_ui/js/pos_ui_utils";

const { onWillUnmount, useState } = owl.hooks;

/**
 * Scan feedback of the Touch & Scan look. The barcode reader of the point of sale
 * still does all the work; this only shows its results:
 * - a product (or weight, price, quantity, GS1) barcode that adds or changes a
 *   line raises the "last scanned" banner and flashes the line in the cart;
 * - an unknown barcode raises an error banner and an error tone, instead of the
 *   blocking popup of the point of sale.
 */
export const omScanBus = new EventTarget();
/** The line flashed in the cart after a scan, read by the cart when it renders. */
export const omScanFlash = shared({ cid: null });
const flash = omScanFlash;

export function omScanNotify(type, detail) {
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

const BANNER_MS = 4500;
const ERROR_MS = 6000;

class OmScanBanner extends PosComponent {
    setup() {
        super.setup();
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
            flash.cid = null;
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
            this.flashLine(detail.cid);
        }
        this.timer = setTimeout(() => this.close(), delay);
    }

    close() {
        clearTimeout(this.timer);
        this.state.kind = null;
    }

    flashLine(cid) {
        clearTimeout(this.flashTimer);
        // Off, then on again: the animation restarts when the same line is scanned twice.
        flash.cid = null;
        this.flashTimer = setTimeout(() => {
            flash.cid = cid;
            document.querySelector(".order-container .orderline.selected")?.scrollIntoView?.({ block: "nearest" });
            this.flashTimer = setTimeout(() => {
                flash.cid = null;
            }, 1300);
        }, 30);
    }
}
OmScanBanner.template = "om_pos_ui.ScanBanner";
Registries.Component.add(OmScanBanner);

export default OmScanBanner;
