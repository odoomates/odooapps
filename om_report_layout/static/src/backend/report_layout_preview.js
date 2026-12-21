/** @odoo-module **/

import { Component, onMounted, onWillUnmount, useEffect, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { _lt } from "@web/core/l10n/translation";
import { standardFieldProps } from "@web/views/fields/standard_field_props";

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
export class OmReportLayoutPreview extends Component {
    static template = "om_report_layout.Preview";
    static props = { ...standardFieldProps };

    setup() {
        this.iframeRef = useRef("iframe");
        this.viewportRef = useRef("viewport");
        this.stageRef = useRef("stage");
        this.state = useState({ percent: 100 });
        this.size = { width: 794, height: 1123 };
        useEffect(
            (value, paperFormat, orientation) => {
                this.size = paperSize(paperFormat, orientation);
                const iframe = this.iframeRef.el;
                if (!iframe || !value) {
                    return;
                }
                const doc = iframe.contentDocument;
                doc.open();
                doc.write(value);
                doc.close();
                const style = doc.createElement("style");
                style.textContent = pageCss(this.size.width, this.size.height);
                doc.head.appendChild(style);
                this.measure();
                for (const img of doc.images) {
                    img.addEventListener("load", () => this.measure());
                }
                iframe.contentWindow.addEventListener("load", () => this.measure());
            },
            () => {
                const data = this.props.record.data;
                return [data[this.props.name], data.paper_format, data.orientation];
            }
        );
        onMounted(() => {
            this.observer = new ResizeObserver(() => this.apply());
            if (this.viewportRef.el) {
                this.observer.observe(this.viewportRef.el);
            }
        });
        onWillUnmount(() => this.observer?.disconnect());
    }

    get hasValue() {
        return Boolean(this.props.record.data[this.props.name]);
    }

    measure() {
        const iframe = this.iframeRef.el;
        const doc = iframe?.contentDocument;
        if (!doc?.documentElement) {
            return;
        }
        updatePageCount(doc);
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
        // the whole page fits in the panel
        let scale = Math.min((viewport.clientWidth - 24) / width, (viewport.clientHeight - 24) / height);
        scale = scale > 0 ? Math.min(scale, 1.5) : 1;
        iframe.style.width = `${width}px`;
        iframe.style.height = `${height}px`;
        iframe.style.transform = `scale(${scale})`;
        stage.style.width = `${Math.ceil(width * scale)}px`;
        stage.style.height = `${Math.ceil(height * scale)}px`;
        this.state.percent = Math.round(scale * 100);
    }
}

OmReportLayoutPreview.displayName = _lt("Report layout preview");
OmReportLayoutPreview.supportedTypes = ["text"];

registry.category("fields").add("om_report_layout_preview", OmReportLayoutPreview);
