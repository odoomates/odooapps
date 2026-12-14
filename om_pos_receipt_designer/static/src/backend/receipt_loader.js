/** @odoo-module **/

import { loadAssets } from "@web/core/assets";
import rpc from "web.rpc";
import { renderReceiptHtml } from "@om_pos_receipt_designer/backend/renderer/receipt_renderer";

let stylesPromise;

/**
 * Styles of the receipt for the preview frames (the receipt styles of the point of sale), and the
 * QR code library of the receipts, loaded on demand by the preview and the gallery.
 */
export function loadReceiptRenderer() {
    stylesPromise =
        stylesPromise ||
        (async () => {
            await loadAssets({ jsLibs: ["/web/static/lib/zxing-library/zxing-library.js"] });
            const cssLibs = await rpc.query({ model: "om.pos.receipt.layout", method: "om_receipt_style_urls", args: [] });
            return { render: renderReceiptHtml, cssLibs };
        })();
    return stylesPromise;
}

/** Full document of a preview frame with the receipt HTML, printed like the point of sale prints it. */
export function receiptDocument(receiptHtml, cssLibs) {
    const html = document.documentElement;
    const links = cssLibs.map((url) => `<link type="text/css" rel="stylesheet" href="${_.escape(url)}"/>`);
    return (
        `<!DOCTYPE html><html lang="${_.escape(html.lang || "en")}" dir="${_.escape(html.dir || "ltr")}">` +
        `<head><meta charset="utf-8"/>${links.join("")}</head>` +
        `<body class="o_om_receipt_frame"><div class="pos-receipt-print">${receiptHtml}</div></body></html>`
    );
}

/** Documents of the receipts of one order for several receipt options ({key: options}). */
export async function renderReceiptDocuments(order, optionsByKey) {
    const { render, cssLibs } = await loadReceiptRenderer();
    const result = {};
    for (const [key, options] of Object.entries(optionsByKey)) {
        if (options === null) {
            result[key] = "";
            continue;
        }
        try {
            result[key] = receiptDocument(await render(order, options), cssLibs);
        } catch (error) {
            console.error(`Receipt preview of ${key} failed`, error);
            result[key] = "";
        }
    }
    return result;
}
