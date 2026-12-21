/** @odoo-module **/

import AbstractField from "web.AbstractField";
import { _lt, _t } from "web.core";
import { sprintf } from "@web/core/utils/strings";
import fieldRegistry from "web.field_registry";

// paper sizes in CSS pixels (96 dpi), portrait
const PAPER_SIZES = {
    A4: [794, 1123],
    Letter: [816, 1056],
    Legal: [816, 1344],
    A5: [559, 794],
};

export function paperSize(format, orientation) {
    const [width, height] = PAPER_SIZES[format] || PAPER_SIZES.A4;
    return orientation === "Landscape" ? { width: height, height: width } : { width, height };
}

/**
 * The first page of the document on a sheet of paper: the header at the top, the footer at the
 * bottom and the body cut (fading out) between them. Print test PDF gives the exact pages.
 */
export function pageCss(width, height) {
    return `
    html, body { background: #ffffff !important; }
    body { padding: 0 !important; margin: 0 !important; width: ${width}px; max-width: none !important; overflow: hidden !important; }
    #wrapwrap > main { display: flex; flex-direction: column; height: ${height}px; overflow: hidden; }
    .om_rl_header, .om_rl_footer { flex: 0 0 auto; }
    .article { position: relative; flex: 1 1 auto; min-height: 0; overflow: hidden; }
    .article::after { content: ""; position: absolute; left: 0; right: 0; bottom: 0; height: 90px;
        background: linear-gradient(rgba(255, 255, 255, 0), #ffffff); pointer-events: none; }
    .om_rl_watermark { position: absolute !important; }
`;
}

/** Number of pages of the document, estimated from the body height (shown in "Page 1 of N"). */
export function updatePageCount(doc) {
    const article = doc.querySelector(".article");
    if (!article || !article.clientHeight) {
        return;
    }
    const pages = Math.max(1, Math.ceil(article.scrollHeight / article.clientHeight));
    for (const el of doc.querySelectorAll("[data-om-rl-topage]")) {
        el.textContent = String(pages);
    }
}

/**
 * Live preview of a report printed with the layout being designed: the report HTML rendered by
 * the server, in an iframe scaled to the width of the panel.
 */
export const OmReportLayoutPreview = AbstractField.extend({
    description: _lt("Report layout preview"),
    className: "o_om_rl_preview",
    supportedFieldTypes: ["text"],

    init() {
        this._super(...arguments);
        this.size = { width: 794, height: 1123 };
        this.percent = 100;
        this.written = null;
    },

    start() {
        this.observer = new ResizeObserver(() => this._apply());
        return this._super(...arguments);
    },

    destroy() {
        if (this.observer) {
            this.observer.disconnect();
        }
        this._super(...arguments);
    },

    /**
     * The field is rendered again after every change of the record: the page is written again
     * only when the HTML or the paper changes.
     *
     * @override
     */
    _render() {
        const data = this.record.data;
        const key = [this.value || "", data.paper_format, data.orientation].join("\u0000");
        if (key === this.written && this.el.querySelector("iframe")) {
            return Promise.resolve();
        }
        this.written = key;
        this.size = paperSize(data.paper_format, data.orientation);
        this.observer.disconnect();
        this.el.innerHTML = "";
        if (!this.value) {
            const empty = this._makeEl("div", "text-muted p-3", this.el);
            empty.textContent = _t("No preview: choose a report and a document to print.");
            return Promise.resolve();
        }
        const frame = this._makeEl("div", "o_om_rl_frame", this.el);
        this.viewport = this._makeEl("div", "o_om_rl_viewport", frame);
        this.stage = this._makeEl("div", "o_om_rl_stage", this.viewport);
        this.iframe = this._makeEl("iframe", "o_om_rl_iframe", this.stage);
        this.iframe.setAttribute("src", "about:blank");
        // an iframe moved in the page loads again, empty: the page is written again
        this.iframe.addEventListener("load", () => {
            this._writePage();
            this._measure();
        });
        this.hint = this._makeEl("div", "o_om_rl_hint small text-muted px-1", frame);
        this._writePage();
        this.observer.observe(this.viewport);
        return Promise.resolve();
    },

    _makeEl(tag, className, parent) {
        const el = document.createElement(tag);
        el.className = className;
        parent.appendChild(el);
        return el;
    },

    _writePage() {
        const iframe = this.iframe;
        let doc = iframe.contentDocument;
        // not in the page yet (written when it loads), or already written
        if (!doc || !doc.documentElement || doc.documentElement.hasAttribute("data-om-rl-page")) {
            return;
        }
        doc.open();
        doc.write(this.value);
        doc.close();
        doc = iframe.contentDocument;
        doc.documentElement.setAttribute("data-om-rl-page", "1");
        const style = doc.createElement("style");
        style.textContent = pageCss(this.size.width, this.size.height);
        doc.head.appendChild(style);
        this._measure();
        for (const img of doc.images) {
            img.addEventListener("load", () => this._measure());
        }
    },

    _measure() {
        const doc = this.iframe && this.iframe.contentDocument;
        if (!doc || !doc.documentElement) {
            return;
        }
        updatePageCount(doc);
        this._apply();
    },

    _apply() {
        const { iframe, viewport, stage } = this;
        if (!iframe || !viewport || !stage || !viewport.isConnected) {
            return;
        }
        const { width, height } = this.size;
        // the whole page fits in the panel
        let scale = Math.min((viewport.clientWidth - 24) / width, (viewport.clientHeight - 24) / height);
        scale = scale > 0 ? Math.min(scale, 1.5) : 1;
        iframe.style.width = `${width}px`;
        iframe.style.height = `${height}px`;
        iframe.style.transform = `scale(${scale})`;
        stage.style.width = `${Math.ceil(width * scale)}px`;
        stage.style.height = `${Math.ceil(height * scale)}px`;
        this.percent = Math.round(scale * 100);
        this.hint.textContent = sprintf(
            _t("First page (%s), the rest of the document is cut. Print test PDF shows the exact pages."),
            `${this.percent}%`
        );
    },
});

fieldRegistry.add("om_report_layout_preview", OmReportLayoutPreview);
