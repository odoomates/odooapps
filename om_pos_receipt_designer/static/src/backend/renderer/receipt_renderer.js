/** @odoo-module **/

import { omReceiptState, omWhiteImage } from "@om_pos_receipt_designer/receipt/receipt_values";
import { makeReceiptData, makeReceiptPos } from "@om_pos_receipt_designer/backend/renderer/receipt_order";

const { Component } = owl;

/** WrappedProductNameLines of the point of sale (template only). */
class OmPreviewWrappedProductNameLines extends Component {}
OmPreviewWrappedProductNameLines.template = "WrappedProductNameLines";

/**
 * The receipt of the point of sale (OrderReceipt, with the designer templates) for the printed data
 * of an order: same template and same getters as the receipt component of the point of sale.
 */
class OmPreviewOrderReceipt extends Component {
    setup() {
        this.omState = omReceiptState(this.props.receipt, this.env.pos);
    }
    get receipt() {
        return this.omState.receipt;
    }
    get omr() {
        return this.omState.omr;
    }
    get isTaxIncluded() {
        return Math.abs(this.receipt.subtotal - this.receipt.total_with_tax) <= 0.000001;
    }
    isSimple(line) {
        return (
            line.discount === 0 &&
            line.is_in_unit &&
            line.quantity === 1 &&
            !(line.display_discount_policy == "without_discount" && line.price < line.price_lst)
        );
    }
}
OmPreviewOrderReceipt.template = "OrderReceipt";
OmPreviewOrderReceipt.components = { WrappedProductNameLines: OmPreviewWrappedProductNameLines };

const logos = {};

/** Logo of the company as the point of sale prints it (company logo loader of the POS models). */
function companyLogo(companyId) {
    logos[companyId] =
        logos[companyId] ||
        new Promise((resolve) => {
            const img = new Image();
            img.onload = () => {
                let ratio = 1;
                const targetwidth = 300;
                const maxheight = 150;
                if (img.width !== targetwidth) {
                    ratio = targetwidth / img.width;
                }
                if (img.height * ratio > maxheight) {
                    ratio = maxheight / img.height;
                }
                const canvas = document.createElement("canvas");
                canvas.width = Math.floor(img.width * ratio);
                canvas.height = Math.floor(img.height * ratio);
                canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
                resolve(canvas.toDataURL());
            };
            img.onerror = () => resolve("");
            img.crossOrigin = "anonymous";
            img.src = `/web/image?model=res.company&id=${companyId}&field=logo`;
        });
    return logos[companyId];
}

/**
 * HTML of the receipt of an order with receipt layout options, rendered by the receipt template of
 * the point of sale (with the designer templates), as the point of sale renders it to print it.
 */
export async function renderReceiptHtml(order, options) {
    const logo = await companyLogo(order.company.id);
    const receipt = makeReceiptData(order, { options, logo });
    if (options && options.logo_white_image) {
        receipt.om_receipt.logo_white = await omWhiteImage(logo);
    }
    // the receipt templates format the amounts with env.pos (the point of sale)
    class OmReceipt extends OmPreviewOrderReceipt {}
    OmReceipt.env = Object.assign(Object.create(Component.env), { pos: makeReceiptPos(order) });
    const container = document.createElement("div");
    container.style.cssText = "position: fixed; left: -10000px; top: 0; width: 800px;";
    document.body.appendChild(container);
    const receiptComponent = new OmReceipt(null, { receipt });
    try {
        await receiptComponent.mount(container);
        return receiptComponent.el.outerHTML;
    } finally {
        receiptComponent.destroy();
        container.remove();
    }
}
