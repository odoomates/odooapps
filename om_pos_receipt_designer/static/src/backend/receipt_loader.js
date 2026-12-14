/** @odoo-module **/

import { getBundle, loadBundle } from "@web/core/assets";
import { escape } from "@web/core/utils/strings";

let rendererPromise;

/**
 * Receipt components of the point of sale (and the designer patches), loaded on demand by the
 * preview and the gallery, with the styles of the receipt for the preview frames.
 */
export function loadReceiptRenderer() {
    rendererPromise ||= (async () => {
        await loadBundle("om_pos_receipt_designer.receipt_renderer");
        const { cssLibs } = await getBundle("om_pos_receipt_designer.receipt_style");
        const module = odoo.loader.modules.get("@om_pos_receipt_designer/backend/renderer/receipt_renderer");
        return { render: module.renderReceiptHtml, cssLibs };
    })();
    return rendererPromise;
}

/** Full document of a preview frame with the receipt HTML. */
export function receiptDocument(receiptHtml, cssLibs) {
    const html = document.documentElement;
    const links = cssLibs.map((url) => `<link type="text/css" rel="stylesheet" href="${escape(url)}"/>`);
    return (
        `<!DOCTYPE html><html lang="${escape(html.lang || "en")}" dir="${escape(html.dir || "ltr")}">` +
        `<head><meta charset="utf-8"/>${links.join("")}</head>` +
        `<body class="o_om_receipt_frame">${receiptHtml}</body></html>`
    );
}

/** Documents of the receipts of one order for several receipt options ({key: options}). */
export async function renderReceiptDocuments(env, order, optionsByKey) {
    const { render, cssLibs } = await loadReceiptRenderer();
    const result = {};
    for (const [key, options] of Object.entries(optionsByKey)) {
        if (options === null) {
            result[key] = "";
            continue;
        }
        try {
            result[key] = receiptDocument(await render(env, order, options), cssLibs);
        } catch (error) {
            console.error(`Receipt preview of ${key} failed`, error.cause || error);
            result[key] = "";
        }
    }
    return result;
}
