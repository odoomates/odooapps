/** @odoo-module */

import { ProductScreen } from "@point_of_sale/app/screens/product_screen/product_screen";
import { patch } from "@web/core/utils/patch";
import { onMounted, onWillUnmount, reactive, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { ConfirmPopup } from "@point_of_sale/app/utils/confirm_popup/confirm_popup";
import { ControlButtonPopup } from "@point_of_sale/app/screens/product_screen/control_buttons/control_buttons_popup";
import { isDashUi, isModernUi, isTouchUi, uiOption, uiStyle } from "@om_pos_ui/app/pos_ui_utils";
import { omScanFlash } from "@om_pos_ui/app/scan/scan_feedback";

const KEYPAD_KEY = "om_pos_ui.keypad_hidden";

function readKeypadHidden() {
    try {
        return browser.localStorage.getItem(KEYPAD_KEY) === "1";
    } catch {
        return false;
    }
}

/**
 * Touch & Scan: the keypad slides in under the cart; a cashier can hide it on the device.
 * Dashboard, Clean, Dark Elegant, Big Touch and Restaurant looks: the keypad stays closed,
 * so the cart lines get the room; it opens from the keypad button or when the cashier
 * taps a line. A browser driven by automation (scripted checks) keeps it open.
 */
export const omKeypad = reactive({ hidden: readKeypadHidden(), open: false });

export function omKeypadAutomated() {
    return Boolean(browser.navigator?.webdriver);
}

/** The product screen shown now, for the More tile of the category sidebar. */
export const omProductScreen = { current: null };

/** Action tiles shown under the cart by the looks built on Touch & Scan; the rest go to More. */
const DASH_BUTTONS = {
    retail: [
        "OmOrdersButton",
        "OmCustomerButton",
        "OrderlineCustomerNoteButton",
        "OmDiscountButton",
        "SaveButton",
    ],
    restaurant: ["CustomerButton", "OrderlineNoteButton", "SplitBillButton", "TransferOrderButton"],
};

patch(ProductScreen.prototype, {
    setup() {
        super.setup(...arguments);
        // Owl 2: shared state is read through useState so the screen renders again on change.
        this.omKeypadState = useState(omKeypad);
        // The line flashed in the cart after a scan.
        this.omFlash = useState(omScanFlash);
        onMounted(() => {
            omProductScreen.current = this;
        });
        onWillUnmount(() => {
            if (omProductScreen.current === this) {
                omProductScreen.current = null;
            }
        });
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
    get omKeypadHidden() {
        if (this.omDash) {
            return !this.omKeypadState.open && !omKeypadAutomated();
        }
        return this.omTouch && this.omKeypadState.hidden;
    },
    get omKeypadTitle() {
        return this.omKeypadHidden ? _t("Show keypad") : _t("Hide keypad");
    },
    get omShowKeypadToggle() {
        return this.omTouch && Boolean(this.currentOrder?.get_selected_orderline());
    },
    omToggleKeypad() {
        if (this.omDash) {
            this.omKeypadState.open = this.omKeypadHidden;
            return;
        }
        this.omKeypadState.hidden = !this.omKeypadState.hidden;
        try {
            browser.localStorage.setItem(KEYPAD_KEY, this.omKeypadState.hidden ? "1" : "0");
        } catch {
            // Storage blocked: the choice lasts until the page is reloaded.
        }
    },
    /** The looks colour the mode keys and the erase key of the keypad. */
    getNumpadButtons() {
        const buttons = super.getNumpadButtons(...arguments);
        if (!this.omModern) {
            return buttons;
        }
        const classes = {
            quantity: "numpad-qty",
            discount: "numpad-discount",
            price: "numpad-price",
            Backspace: "o_colorlist_item_color_transparent_1",
        };
        return buttons.map((button) =>
            classes[button.value]
                ? { ...button, class: `${button.class || ""} ${classes[button.value]}`.trim() }
                : button
        );
    },
    // ------------------------------------------------------------------
    // Action buttons under the cart
    // ------------------------------------------------------------------
    /** The names of the buttons shown under the cart; null when every button is shown. */
    get omVisibleButtonNames() {
        if (!this.omDash) {
            return null;
        }
        return this.omStyle === "restaurant" && this.pos.config.module_pos_restaurant
            ? DASH_BUTTONS.restaurant
            : DASH_BUTTONS.retail;
    },
    get omControlButtons() {
        const all = this.controlButtons;
        const names = this.omVisibleButtonNames;
        if (!names) {
            return all.filter((cb) => cb.name !== "OmMoreButton");
        }
        const shown = names.map((name) => all.find((cb) => cb.name === name)).filter(Boolean);
        const more = all.find((cb) => cb.name === "OmMoreButton");
        return more && this.omMoreButtons.length ? [...shown, more] : shown;
    },
    /** Looks built on Touch & Scan: the buttons not shown under the cart. */
    get omMoreButtons() {
        const names = this.omVisibleButtonNames || [];
        return this.controlButtons.filter((cb) => !names.includes(cb.name) && cb.name !== "OmMoreButton");
    },
    omShowMore() {
        return this.popup.add(ControlButtonPopup, { controlButtons: this.omMoreButtons });
    },
    // ------------------------------------------------------------------
    // Cart
    // ------------------------------------------------------------------
    /** Classes of an order line: the stock ones, and the flash after a scan. */
    omLineClasses(line) {
        return {
            ...line.getDisplayClasses(),
            selected: line.selected,
            "om-flash": Boolean(this.omFlash.uuid) && this.omFlash.uuid === line.uuid,
        };
    },
    /** Display values of a line; the looks built on Touch & Scan add the product image. */
    omLineData(line) {
        const data = line.getDisplayData();
        if (this.omDash && this.pos.show_product_images && !line.comboParent) {
            const image = line.get_product()?.getImageUrl?.();
            if (image) {
                return { ...data, imageSrc: image };
            }
        }
        return data;
    },
    selectLine(orderline) {
        // Looks with a closed keypad: a tap on a line opens it.
        if (isDashUi(this.pos.config)) {
            omKeypad.open = true;
        }
        return super.selectLine(...arguments);
    },
    get omCartCount() {
        return this.currentOrder?.get_orderlines().filter((line) => !line.comboParent).length || 0;
    },
    /** Restaurant: the table of the order, else the name of the order. */
    get omTableTitle() {
        const order = this.currentOrder;
        if (!order) {
            return "";
        }
        const table = order.getTable?.() || this.pos.table;
        if (table) {
            return _t("Table %s", table.name);
        }
        return order.get_name?.() || "";
    },
    get omCanClear() {
        const order = this.currentOrder;
        return Boolean(
            order &&
                !order.finalized &&
                !order._isRefundOrder() &&
                order.get_orderlines().length &&
                order.get_orderlines().every((line) => this.omShowLineButtons(line) || line.comboParent)
        );
    },
    async omClearCart() {
        const { confirmed } = await this.popup.add(ConfirmPopup, {
            title: _t("Clear the cart?"),
            body: _t("All the lines of this order are removed."),
            confirmText: _t("Clear"),
        });
        if (!confirmed) {
            return;
        }
        const order = this.currentOrder;
        for (const line of [...order.get_orderlines()].reverse()) {
            if (line.comboParent || !order.get_orderlines().includes(line)) {
                continue;
            }
            this.omSelectForEdit(line);
            await this.updateSelectedOrderline({ buffer: null, key: "Backspace" });
        }
        this.numberBuffer.reset();
    },
    omUnitPrice(line) {
        const product = line.get_product();
        const unit = product?.to_weight && line.get_unit() ? ` / ${line.get_unit().name}` : "";
        return `${this.env.utils.formatCurrency(line.get_unit_display_price())}${unit}`;
    },
    omLineQty(line) {
        return this.env.utils.formatProductQty(line.get_quantity(), false);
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
                !line.comboParent &&
                !line.refunded_orderline_id &&
                !line.isTipLine()
        );
    },
    omCanStep(line) {
        const qty = line.get_quantity();
        return !line.get_product()?.to_weight && qty > 0 && Number.isInteger(qty);
    },
    /**
     * The quick line buttons go through the same path as the numpad
     * (updateSelectedOrderline), so every rule of the stock numpad applies:
     * refunds, tips, lines already sent to the kitchen, access rights.
     */
    async omStepLine(ev, line, delta) {
        ev.stopPropagation();
        this.omSelectForEdit(line);
        const qty = line.get_quantity() + delta;
        if (qty <= 0) {
            await this.updateSelectedOrderline({ buffer: null, key: "Backspace" });
        } else {
            await this.updateSelectedOrderline({ buffer: String(qty), key: "+" });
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
        if (this.currentOrder.get_selected_orderline() !== line) {
            this.currentOrder.select_orderline(line);
        }
        this.pos.numpadMode = "quantity";
    },
});
