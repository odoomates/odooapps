import { mountComponent } from "@web/env";
import { OrderReceipt } from "@point_of_sale/app/screens/receipt_screen/receipt/order_receipt";
import {
    makeReceiptData,
    receiptFormatCurrency,
} from "@om_pos_receipt_designer/backend/renderer/receipt_order";

/**
 * HTML of the receipt of an order with receipt layout options, rendered by the receipt component of
 * the point of sale (with the designer patches), as the point of sale renders it to print it.
 */
export async function renderReceiptHtml(env, order, options) {
    const container = document.createElement("div");
    container.style.cssText = "position: fixed; left: -10000px; top: 0; width: 800px;";
    document.body.appendChild(container);
    const data = makeReceiptData(order, { options });
    let app;
    try {
        app = await mountComponent(OrderReceipt, container, {
            env,
            props: { data, formatCurrency: receiptFormatCurrency(order.currency_id) },
        });
        const receipt = container.firstElementChild;
        receipt.classList.add("pos-receipt-print");
        return receipt.outerHTML;
    } finally {
        app?.destroy();
        container.remove();
    }
}
