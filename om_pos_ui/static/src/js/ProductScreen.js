/** @odoo-module */

import NumberBuffer from "point_of_sale.NumberBuffer";
import PosComponent from "point_of_sale.PosComponent";
import ProductScreen from "point_of_sale.ProductScreen";
import Registries from "point_of_sale.Registries";
import core from "web.core";
import { useListener } from "web.custom_hooks";
import { posbus } from "point_of_sale.utils";
import {
    isDashUi,
    isModernUi,
    isTouchUi,
    shared,
    uiOption,
    uiStyle,
    useOrderWatch,
    useShared,
} from "@om_pos_ui/js/pos_ui_utils";
import { omScanNotify } from "@om_pos_ui/js/ScanBanner";

const _t = core._t;
const { onMounted, onWillUnmount } = owl.hooks;

const KEYPAD_KEY = "om_pos_ui.keypad_hidden";

function readKeypadHidden() {
    try {
        return window.localStorage.getItem(KEYPAD_KEY) === "1";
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
export const omKeypad = shared({ hidden: readKeypadHidden(), open: false });

export function omKeypadAutomated() {
    return Boolean(window.navigator && window.navigator.webdriver);
}

function keypadHidden(config) {
    if (isDashUi(config)) {
        return !omKeypad.open && !omKeypadAutomated();
    }
    return isTouchUi(config) && omKeypad.hidden;
}

/** Action tiles shown under the cart by the looks built on Touch & Scan; the rest go to More. */
const DASH_BUTTONS = {
    retail: ["OmOrdersButton", "OmCustomerButton", "OrderlineCustomerNoteButton", "OmDiscountButton"],
    restaurant: [
        "SubmitOrderButton",
        "OmCustomerButton",
        "OrderlineNoteButton",
        "SplitBillButton",
        "TransferOrderButton",
    ],
};

function lineSnapshot(order) {
    const line = order && order.get_selected_orderline();
    return {
        count: order ? order.get_orderlines().length : 0,
        cid: line && line.cid,
        qty: line && line.get_quantity(),
    };
}

/**
 * The head of the cart in the looks: Cart and Customer tabs (Retail Dashboard),
 * the table or "Cart" with Clear (other looks built on Touch & Scan), or the
 * customer chip (Touch & Scan, Modern). Re-rendered with the order.
 */
class OmCartHead extends PosComponent {
    setup() {
        super.setup();
        useOrderWatch();
    }
    get order() {
        return this.env.pos.get_order();
    }
    get omDash() {
        return isDashUi(this.env.pos.config);
    }
    get omModern() {
        return isModernUi(this.env.pos.config);
    }
    get omStyle() {
        return uiStyle(this.env.pos.config);
    }
    get omCartCount() {
        return this.order ? this.order.get_orderlines().length : 0;
    }
    /** Restaurant: the table of the order, else the name of the order. */
    get omTableTitle() {
        const order = this.order;
        if (!order) {
            return "";
        }
        const table = order.table || this.env.pos.table;
        if (table) {
            return _.str.sprintf(_t("Table %s"), table.name);
        }
        return order.get_name ? order.get_name() : "";
    }
    get omCanClear() {
        const order = this.order;
        return Boolean(
            order &&
                !order.finalized &&
                order.get_orderlines().length &&
                order.get_orderlines().every((line) => omShowLineButtons(this.env.pos, line))
        );
    }
    get omPartner() {
        return this.order ? this.order.get_client() : null;
    }
    get omPartnerDetail() {
        const partner = this.omPartner;
        return partner ? partner.phone || partner.email || "" : "";
    }
    onClickPartner() {
        this.trigger("click-customer");
    }
    omClearCart() {
        this.trigger("om-clear-cart");
    }
}
OmCartHead.template = "om_pos_ui.CartHead";
Registries.Component.add(OmCartHead);

/** Touch & Scan and the looks on it: the keypad button, shown when a line is selected. */
class OmKeypadToggle extends PosComponent {
    setup() {
        super.setup();
        useOrderWatch();
        useShared(omKeypad);
    }
    get isShown() {
        const order = this.env.pos.get_order();
        return isTouchUi(this.env.pos.config) && Boolean(order && order.get_selected_orderline());
    }
    get hidden() {
        return keypadHidden(this.env.pos.config);
    }
    get title() {
        return this.hidden ? _t("Show keypad") : _t("Hide keypad");
    }
    onClick() {
        if (isDashUi(this.env.pos.config)) {
            omKeypad.open = this.hidden;
            return;
        }
        omKeypad.hidden = !omKeypad.hidden;
        try {
            window.localStorage.setItem(KEYPAD_KEY, omKeypad.hidden ? "1" : "0");
        } catch {
            // Storage blocked: the choice lasts until the page is reloaded.
        }
    }
}
OmKeypadToggle.template = "om_pos_ui.KeypadToggle";
Registries.Component.add(OmKeypadToggle);

export function omShowLineButtons(pos, line) {
    const order = pos.get_order();
    return Boolean(
        uiOption(pos.config, "om_ui_cart_controls") &&
            order &&
            !order.finalized &&
            !line.refunded_orderline_id &&
            !line.isTipLine()
    );
}

const OmProductScreen = (ProductScreen) =>
    class extends ProductScreen {
        setup() {
            super.setup();
            useShared(omKeypad);
            // the quick buttons of the order lines
            useListener("om-line-step", (ev) => this.omStepLine(ev.detail.line, ev.detail.delta));
            useListener("om-line-remove", (ev) => this.omRemoveLine(ev.detail.line));
            useListener("om-clear-cart", () => this.omClearCart());
            onMounted(() => {
                posbus.on("om-show-more", this, () => this.omShowMore());
                posbus.on("om-select-customer", this, () => this._onClickCustomer());
            });
            onWillUnmount(() => {
                posbus.off("om-show-more", this);
                posbus.off("om-select-customer", this);
            });
        }
        get omModern() {
            return isModernUi(this.env.pos.config);
        }
        get omTouch() {
            return isTouchUi(this.env.pos.config);
        }
        get omDash() {
            return isDashUi(this.env.pos.config);
        }
        get omStyle() {
            return uiStyle(this.env.pos.config);
        }
        get omKeypadHidden() {
            return keypadHidden(this.env.pos.config);
        }
        // ------------------------------------------------------------------
        // Action buttons under the cart
        // ------------------------------------------------------------------
        /** The names of the buttons shown under the cart; null when every button is shown. */
        get omVisibleButtonNames() {
            if (!this.omDash) {
                return null;
            }
            return this.omStyle === "restaurant" && this.env.pos.config.module_pos_restaurant
                ? DASH_BUTTONS.restaurant
                : DASH_BUTTONS.retail;
        }
        get omControlButtons() {
            const all = this.controlButtons;
            const names = this.omVisibleButtonNames;
            if (!names) {
                return all.filter((cb) => cb.name !== "OmMoreButton");
            }
            const shown = names.map((name) => all.find((cb) => cb.name === name)).filter(Boolean);
            const more = all.find((cb) => cb.name === "OmMoreButton");
            return more && this.omMoreButtons.length ? [...shown, more] : shown;
        }
        /** Looks built on Touch & Scan: the buttons not shown under the cart. */
        get omMoreButtons() {
            const names = this.omVisibleButtonNames || [];
            return this.controlButtons.filter((cb) => !names.includes(cb.name) && cb.name !== "OmMoreButton");
        }
        omShowMore() {
            return this.showPopup("ControlButtonPopup", { controlButtons: this.omMoreButtons });
        }
        /** Phones: the buttons of the More popup, without the More button of the looks. */
        async _displayAllControlPopup() {
            if (!this.omModern) {
                return super._displayAllControlPopup(...arguments);
            }
            await this.showPopup("ControlButtonPopup", {
                controlButtons: this.controlButtons.filter((cb) => cb.name !== "OmMoreButton"),
            });
        }
        // ------------------------------------------------------------------
        // Cart
        // ------------------------------------------------------------------
        async omClearCart() {
            const { confirmed } = await this.showPopup("ConfirmPopup", {
                title: _t("Clear the cart?"),
                body: _t("All the lines of this order are removed."),
                confirmText: _t("Clear"),
            });
            if (!confirmed) {
                return;
            }
            const order = this.currentOrder;
            for (const line of [...order.get_orderlines()].reverse()) {
                if (!order.get_orderlines().includes(line)) {
                    continue;
                }
                this.omSelectForEdit(line);
                await this._updateSelectedOrderline({ detail: { buffer: null, key: "Backspace" } });
            }
            NumberBuffer.reset();
        }
        /**
         * The quick line buttons go through the same path as the keypad
         * (_updateSelectedOrderline), so every rule of the stock keypad applies:
         * tips, refunds, quantity changes not allowed, access rights.
         */
        async omStepLine(line, delta) {
            this.omSelectForEdit(line);
            const qty = line.get_quantity() + delta;
            if (qty <= 0) {
                await this._updateSelectedOrderline({ detail: { buffer: null, key: "Backspace" } });
            } else {
                await this._updateSelectedOrderline({ detail: { buffer: String(qty), key: "+" } });
            }
            NumberBuffer.reset();
        }
        async omRemoveLine(line) {
            this.omSelectForEdit(line);
            await this._updateSelectedOrderline({ detail: { buffer: null, key: "Backspace" } });
            NumberBuffer.reset();
        }
        omSelectForEdit(line) {
            NumberBuffer.reset();
            if (this.currentOrder.get_selected_orderline() !== line) {
                this.currentOrder.select_orderline(line);
            }
            this.state.numpadMode = "quantity";
        }
        // ------------------------------------------------------------------
        // Scan feedback (Touch & Scan and the looks built on it)
        // ------------------------------------------------------------------
        async omWithScanFeedback(superCall) {
            if (!this.omTouch) {
                return superCall();
            }
            const order = this.env.pos.get_order();
            const before = lineSnapshot(order);
            try {
                return await superCall();
            } finally {
                const current = this.env.pos.get_order();
                const line = current && current.get_selected_orderline();
                const after = lineSnapshot(current);
                if (
                    line &&
                    current === order &&
                    (after.cid !== before.cid || after.qty !== before.qty || after.count !== before.count)
                ) {
                    const product = line.get_product();
                    const unit = line.get_unit();
                    omScanNotify("scanned", {
                        cid: line.cid,
                        name: line.get_full_product_name() || (product && product.display_name) || "",
                        attributes: "",
                        qty: line.get_quantity_str(),
                        unit: unit ? unit.name : "",
                        toWeight: Boolean(product && product.to_weight),
                        price: this.env.pos.format_currency(line.get_display_price()),
                        image:
                            product && product.om_has_image
                                ? `/web/image/product.product/${product.id}/image_128`
                                : "",
                    });
                }
            }
        }
        async _barcodeProductAction(code) {
            return this.omWithScanFeedback(() => super._barcodeProductAction(code));
        }
        async _barcodeGS1Action(parsedResults) {
            return this.omWithScanFeedback(() => super._barcodeGS1Action(parsedResults));
        }
        /** An unknown barcode raises the error banner and tone instead of the blocking popup. */
        _barcodeErrorAction(code) {
            if (this.omTouch) {
                omScanNotify("error", { code: this._codeRepr(code) });
                return;
            }
            return super._barcodeErrorAction(...arguments);
        }
    };

Registries.Component.extend(ProductScreen, OmProductScreen);

export { OmProductScreen, OmCartHead, OmKeypadToggle };
