import { Component, onMounted, onWillUnmount, proxy, signal, t, useEffect, useProps } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { browser } from "@web/core/browser/browser";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

const ZOOM_KEY = "om_pos_receipt_designer.preview_zoom";
const PAD = 24;

/**
 * The receipt at 100% in a dialog, with a Print button (browser print of the receipt only).
 */
export class OmReceiptFullDialog extends Component {
    static template = "om_pos_receipt_designer.ReceiptFullDialog";
    static components = { Dialog };
    props = useProps({ html: t.string(), close: t.function() });
    iframeRef = signal.ref();

    get title() {
        return _t("Receipt");
    }

    onLoad() {
        const iframe = this.iframeRef();
        const doc = iframe?.contentDocument;
        if (!doc) {
            return;
        }
        const receipt = doc.getElementById("pos-receipt");
        iframe.style.width = `${(receipt ? receipt.scrollWidth : 512) + PAD}px`;
        iframe.style.height = `${doc.documentElement.scrollHeight + 8}px`;
    }

    print() {
        this.iframeRef()?.contentWindow.print();
    }
}

/**
 * Live preview of a POS receipt: the receipt HTML (rendered by the server with the real
 * receipt templates) in an iframe, scaled to fit the panel by default ("Fit"), or at a fixed
 * zoom with scrolling inside the panel. The zoom choice is remembered in the browser.
 */
export class OmReceiptPreviewField extends Component {
    static template = "om_pos_receipt_designer.ReceiptPreviewField";
    props = useProps({ ...standardFieldProps });
    iframeRef = signal.ref();
    viewportRef = signal.ref();
    stageRef = signal.ref();

    setup() {
        this.dialog = useService("dialog");
        const saved = browser.localStorage.getItem(ZOOM_KEY);
        this.zoom = saved && saved !== "fit" ? Number(saved) || "fit" : "fit";
        this.state = proxy({ zoom: this.zoom, percent: 100 });
        this.size = { width: 536, height: 400 };
        useEffect(() => {
            const value = this.props.record.data[this.props.name];
            const iframe = this.iframeRef();
            if (!iframe || !value) {
                return;
            }
            const doc = iframe.contentDocument;
            doc.open();
            doc.write(value);
            doc.close();
            this.measure();
            for (const img of doc.images) {
                img.addEventListener("load", () => this.measure());
            }
        });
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
            if (this.viewportRef()) {
                this.observer.observe(this.viewportRef());
            }
            window.addEventListener("scroll", this.onScroll, true);
            window.addEventListener("resize", this.onScroll);
            this.fitPanel();
        });
        onWillUnmount(() => {
            this.observer?.disconnect();
            window.removeEventListener("scroll", this.onScroll, true);
            window.removeEventListener("resize", this.onScroll);
        });
    }

    get hasValue() {
        return Boolean(this.props.record.data[this.props.name]);
    }

    /**
     * The sticky panel ends at the bottom of the window, wherever it starts (under the title,
     * or right under the control panel once the settings are scrolled).
     */
    fitPanel() {
        const panel = this.viewportRef()?.closest(".o_om_preview_sticky");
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
        const iframe = this.iframeRef();
        const doc = iframe?.contentDocument;
        if (!doc?.documentElement) {
            return;
        }
        const receipt = doc.getElementById("pos-receipt");
        iframe.style.height = "0px";
        this.size = {
            width: (receipt ? receipt.scrollWidth : 512) + PAD,
            height: doc.documentElement.scrollHeight + 8,
        };
        this.apply();
    }

    apply() {
        const iframe = this.iframeRef();
        const viewport = this.viewportRef();
        const stage = this.stageRef();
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
        this.dialog.add(OmReceiptFullDialog, { html: this.props.record.data[this.props.name] });
    }
}

registry.category("fields").add("om_receipt_preview", {
    component: OmReceiptPreviewField,
    displayName: _t("Receipt preview"),
    supportedTypes: ["text"],
});
