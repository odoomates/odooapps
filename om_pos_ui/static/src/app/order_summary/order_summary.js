import { OrderSummary } from "@point_of_sale/app/screens/product_screen/order_summary/order_summary";
import { patch } from "@web/core/utils/patch";
import { useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { isDashUi, isModernUi, isTouchUi, uiOption, uiStyle } from "@om_pos_ui/app/pos_ui_utils";
import { omKeypad } from "@om_pos_ui/app/product_screen/product_screen";
import { omScanFlash } from "@om_pos_ui/app/scan/scan_feedback";

/**
 * Customer chip and quick line buttons. The buttons go through the same path as
 * the numpad (updateSelectedOrderline), so every rule of the stock numpad applies:
 * refunds, tips, service fees, lines already sent, access rights.
 */
patch(OrderSummary.prototype, {
    setup() {
        super.setup(...arguments);
        // The line flashed in the cart after a scan.
        this.omFlash = useState(omScanFlash);
    },
    /** Classes of an order line: the stock ones, and the flash after a scan. */
    omLineClasses(line) {
        return {
            ...line.getDisplayClasses(),
            selected: line.isSelected(),
            "om-flash": Boolean(this.omFlash.uuid) && this.omFlash.uuid === line.uuid,
        };
    },
    /** Display values of a line; the looks built on Touch & Scan add the product image. */
    omLineData(line) {
        const data = line.getDisplayData();
        if (this.omDash && this.pos.config.show_product_images && !line.combo_parent_id) {
            const image = line.product_id?.getImageUrl?.();
            if (image) {
                return { ...data, imageSrc: image };
            }
        }
        return data;
    },
    clickLine(ev, orderline) {
        // Looks with a closed keypad: a tap on a line opens it.
        if (isDashUi(this.pos.config)) {
            omKeypad.open = true;
        }
        return super.clickLine(...arguments);
    },
    get omModern() {
        return isModernUi(this.pos.config);
    },
    get omTouch() {
        return isTouchUi(this.pos.config);
    },
    get omDash() {
        return isDashUi(this.pos.config);
    },
    get omStyle() {
        return uiStyle(this.pos.config);
    },
    get omCartCount() {
        return this.currentOrder?.get_orderlines().filter((line) => !line.combo_parent_id).length || 0;
    },
    /** Restaurant: the table of the order, else the name of the order. */
    get omTableTitle() {
        const order = this.currentOrder;
        if (!order) {
            return "";
        }
        if (order.table_id) {
            return _t("Table %s", order.table_id.table_number);
        }
        return order.floating_order_name || order.getName?.() || "";
    },
    get omCanClear() {
        const order = this.currentOrder;
        return Boolean(
            order &&
                !order.finalized &&
                !order._isRefundOrder() &&
                order.get_orderlines().length &&
                order.get_orderlines().every((line) => this.omShowLineButtons(line) || line.combo_parent_id)
        );
    },
    omClearCart() {
        this.dialog.add(ConfirmationDialog, {
            title: _t("Clear the cart?"),
            body: _t("All the lines of this order are removed."),
            confirmLabel: _t("Clear"),
            confirm: async () => {
                const order = this.currentOrder;
                for (const line of [...order.get_orderlines()].reverse()) {
                    if (line.combo_parent_id || !line.order_id) {
                        continue;
                    }
                    this.omSelectForEdit(line);
                    await this.updateSelectedOrderline({ buffer: null, key: "Backspace" });
                }
                this.numberBuffer.reset();
            },
            cancel: () => {},
        });
    },
    omUnitPrice(line) {
        const uom = line.product_id?.uom_id;
        const unit = line.product_id?.to_weight && uom ? ` / ${uom.name}` : "";
        return `${this.env.utils.formatCurrency(line.get_unit_display_price())}${unit}`;
    },
    omLineQty(line) {
        return this.env.utils.formatProductQty(line.qty, false);
    },
    get omPartner() {
        return this.currentOrder?.get_partner();
    },
    get omPartnerDetail() {
        const partner = this.omPartner;
        return partner ? partner.phone || partner.email || "" : "";
    },
    omShowLineButtons(line) {
        const order = this.currentOrder;
        return Boolean(
            uiOption(this.pos.config, "om_ui_cart_controls") &&
                order &&
                !order.finalized &&
                !order._isRefundOrder() &&
                !line.combo_parent_id &&
                !line.refunded_orderline_id &&
                !line.isTipLine()
        );
    },
    omCanStep(line) {
        return !line.product_id?.to_weight && line.qty > 0 && Number.isInteger(line.qty);
    },
    async omStepLine(ev, line, delta) {
        ev.stopPropagation();
        this.omSelectForEdit(line);
        const qty = line.get_quantity() + delta;
        if (qty <= 0) {
            await this.updateSelectedOrderline({ buffer: null, key: "Backspace" });
        } else {
            await this.updateSelectedOrderline({ buffer: qty, key: "+" });
        }
        this.numberBuffer.reset();
    },
    async omRemoveLine(ev, line) {
        ev.stopPropagation();
        this.omSelectForEdit(line);
        await this.updateSelectedOrderline({ buffer: null, key: "Backspace" });
        this.numberBuffer.reset();
    },
    omSelectForEdit(line) {
        this.numberBuffer.reset();
        if (!line.isSelected()) {
            this.pos.selectOrderLine(this.currentOrder, line);
        }
        this.pos.numpadMode = "quantity";
    },
});
