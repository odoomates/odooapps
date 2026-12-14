/** @odoo-module **/

import { Component, onMounted, onWillUnmount, useEffect, useRef, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { browser } from "@web/core/browser/browser";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { renderReceiptDocuments } from "./receipt_loader";

const ZOOM_KEY = "om_pos_receipt_designer.preview_zoom";
const PAD = 24;

function receiptWidth(doc) {
    const receipt = doc.querySelector(".pos-receipt");
    return (receipt ? receipt.offsetWidth : 512) + PAD;
}

/**
 * The receipt at 100% in a dialog, with a Print button (browser print of the receipt only).
 */
export class OmReceiptFullDialog extends Component {
    setup() {
        this.iframeRef = useRef("iframe");
    }

    get title() {
        return _t("Receipt");
    }

    onLoad() {
        const iframe = this.iframeRef.el;
        const doc = iframe?.contentDocument;
        if (!doc?.documentElement) {
            return;
        }
        iframe.style.width = `${receiptWidth(doc)}px`;
        iframe.style.height = `${doc.documentElement.scrollHeight + 8}px`;
    }

    print() {
        this.iframeRef.el?.contentWindow.print();
    }
}

/**
 * Live preview of a POS receipt: the receipt component of the point of sale renders the sample
 * order with the options of the layout, in an iframe with the styles of the receipt, scaled to fit
 * the panel by default ("Fit"), or at a fixed zoom with scrolling inside the panel. The zoom choice
 * is remembered in the browser.
 */
export class OmReceiptPreviewField extends Component {
    setup() {
        this.dialog = useService("dialog");
        this.iframeRef = useRef("iframe");
        this.viewportRef = useRef("viewport");
        this.stageRef = useRef("stage");
        const saved = browser.localStorage.getItem(ZOOM_KEY);
        this.zoom = saved && saved !== "fit" ? Number(saved) || "fit" : "fit";
        this.state = useState({ zoom: this.zoom, percent: 100, html: "" });
        this.size = { width: 536, height: 400 };
        this.renderId = 0;
        useEffect(
            (value) => {
                this.renderPreview(value);
            },
            () => [this.props.record.data[this.props.name]]
        );
        useEffect(
            (html) => {
                const iframe = this.iframeRef.el;
                if (!iframe || !html) {
                    return;
                }
                const doc = iframe.contentDocument;
                doc.open();
                doc.write(html);
                doc.close();
                // the size of the receipt changes while its styles, fonts and images load
                this.frameObserver?.disconnect();
                const receipt = doc.querySelector(".pos-receipt");
                if (receipt) {
                    this.frameObserver = new iframe.contentWindow.ResizeObserver(() => this.measure());
                    this.frameObserver.observe(receipt);
                }
                this.measure();
            },
            () => [this.state.html]
        );
        this.onScroll = () => {
            if (!this.frame) {
                this.frame = requestAnimationFrame(() => {
                    this.frame = null;
                    this.fitPanel();
                });
            }
        };
        onMounted(() => {
            this.observer = new ResizeObserver(() => this.apply());
            if (this.viewportRef.el) {
                this.observer.observe(this.viewportRef.el);
            }
            window.addEventListener("scroll", this.onScroll, true);
            window.addEventListener("resize", this.onScroll);
            this.fitPanel();
        });
        onWillUnmount(() => {
            this.observer?.disconnect();
            this.frameObserver?.disconnect();
            window.removeEventListener("scroll", this.onScroll, true);
            window.removeEventListener("resize", this.onScroll);
        });
    }

    async renderPreview(value) {
        const renderId = ++this.renderId;
        if (!value) {
            this.state.html = "";
            return;
        }
        const documents = await renderReceiptDocuments(this.env, value.order, { preview: value.options });
        if (renderId === this.renderId) {
            this.state.html = documents.preview;
        }
    }

    get hasValue() {
        return Boolean(this.props.record.data[this.props.name]);
    }

    /**
     * The sticky panel ends at the bottom of the window, wherever it starts (under the title,
     * or right under the control panel once the settings are scrolled).
     */
    fitPanel() {
        const panel = this.viewportRef.el?.closest(".o_om_preview_sticky");
        if (!panel) {
            return;
        }
        if (window.innerWidth < 1200) {
            panel.style.height = "";
            return;
        }
        const top = Math.max(panel.getBoundingClientRect().top, 0);
        panel.style.height = `${Math.max(window.innerHeight - top - 12, 420)}px`;
    }

    measure() {
        const iframe = this.iframeRef.el;
        const doc = iframe?.contentDocument;
        if (!doc?.documentElement) {
            return;
        }
        iframe.style.height = "0px";
        this.size = {
            width: receiptWidth(doc),
            height: doc.documentElement.scrollHeight + 8,
        };
        this.apply();
    }

    apply() {
        const iframe = this.iframeRef.el;
        const viewport = this.viewportRef.el;
        const stage = this.stageRef.el;
        if (!iframe || !viewport || !stage) {
            return;
        }
        const { width, height } = this.size;
        let scale = this.zoom;
        if (scale === "fit") {
            const availableHeight = viewport.clientHeight - PAD - 32;
            const availableWidth = viewport.clientWidth - PAD;
            scale = Math.min(1, availableHeight / height, availableWidth / width);
            scale = scale > 0 ? scale : 1;
        }
        iframe.style.width = `${width}px`;
        iframe.style.height = `${height}px`;
        iframe.style.transform = `scale(${scale})`;
        stage.style.width = `${Math.ceil(width * scale)}px`;
        stage.style.height = `${Math.ceil(height * scale)}px`;
        viewport.classList.toggle("o_om_fit", this.zoom === "fit");
        this.scale = scale;
        this.state.percent = Math.round(scale * 100);
        this.state.zoom = this.zoom;
    }

    setZoom(zoom) {
        this.zoom = zoom === "fit" ? "fit" : Math.min(3, Math.max(0.2, Math.round(zoom * 10) / 10));
        browser.localStorage.setItem(ZOOM_KEY, String(this.zoom));
        this.apply();
    }

    zoomBy(step) {
        this.setZoom((this.scale || 1) + step);
    }

    openFull() {
        if (this.state.html) {
            this.dialog.add(OmReceiptFullDialog, { html: this.state.html });
        }
    }
}

OmReceiptFullDialog.template = "om_pos_receipt_designer.ReceiptFullDialog";
OmReceiptFullDialog.components = { Dialog };
OmReceiptFullDialog.props = { html: String, close: Function };

OmReceiptPreviewField.template = "om_pos_receipt_designer.ReceiptPreviewField";
OmReceiptPreviewField.props = { ...standardFieldProps };
OmReceiptPreviewField.displayName = _t("Receipt preview");
OmReceiptPreviewField.supportedTypes = ["json"];

registry.category("fields").add("om_receipt_preview", OmReceiptPreviewField);
