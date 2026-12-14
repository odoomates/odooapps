import { ControlButtons } from "@point_of_sale/app/screens/product_screen/control_buttons/control_buttons";
import { NumberPopup } from "@point_of_sale/app/utils/input_popups/number_popup";
import { makeAwaitable } from "@point_of_sale/app/store/make_awaitable_dialog";
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { isDashUi, uiStyle } from "@om_pos_ui/app/pos_ui_utils";

/**
 * Action tiles of the looks built on Touch & Scan. The stock buttons stay (customer,
 * note, save for later, actions); these only add the shortcuts of the mockups.
 */
patch(ControlButtons.prototype, {
    get omDash() {
        return isDashUi(this.pos.config) && !this.props.showRemainingButtons;
    },
    get omStyle() {
        return uiStyle(this.pos.config);
    },
    get omShowOrders() {
        return this.omDash && ["clean", "elegant"].includes(this.omStyle);
    },
    get omRestaurant() {
        return this.omDash && this.omStyle === "restaurant" && this.pos.config.module_pos_restaurant;
    },
    /** Restaurant look, Actions dialog: the discount of the order lives here. */
    get omRestaurantMore() {
        return (
            Boolean(this.props.showRemainingButtons) &&
            uiStyle(this.pos.config) === "restaurant" &&
            this.pos.config.module_pos_restaurant
        );
    },
    get omCanDiscountMore() {
        const order = this.currentOrder;
        return Boolean(
            this.omRestaurantMore &&
                this.omDiscountAllowed &&
                order &&
                !order.finalized &&
                !order._isRefundOrder()
        );
    },
    /** As the % key of the keypad: manual discounts on. */
    get omDiscountAllowed() {
        return Boolean(this.pos.config.manual_discount);
    },
    get omDiscountLabel() {
        return _t("Discount");
    },
    get omCanDiscount() {
        const order = this.currentOrder;
        return Boolean(
            this.omDash &&
                this.omDiscountAllowed &&
                order &&
                !order.finalized &&
                !order._isRefundOrder()
        );
    },
    omDiscountLines() {
        return (this.currentOrder?.get_orderlines() || []).filter(
            (line) =>
                !line.combo_parent_id &&
                !line.refunded_orderline_id &&
                !line.isTipLine() &&
                line.qty > 0
        );
    },
    /** Same discount on every line of the order, as the % key of the keypad does per line. */
    async omClickDiscount() {
        const lines = this.omDiscountLines();
        if (!lines.length) {
            this.notification.add(_t("Add products to the order first."), { type: "warning" });
            return;
        }
        const rates = new Set(lines.map((line) => line.get_discount() || 0));
        const value = await makeAwaitable(this.dialog, NumberPopup, {
            title: _t("Discount on the order (%)"),
            startingValue: rates.size === 1 ? String([...rates][0] || "") : "",
            isValid: (val) => {
                const number = parseFloat(val);
                return !isNaN(number) && number >= 0 && number <= 100;
            },
        });
        if (value === undefined || value === null || value === "") {
            return;
        }
        const discount = parseFloat(value);
        if (isNaN(discount)) {
            return;
        }
        for (const line of lines) {
            await this.pos.setDiscountFromUI(line, discount);
        }
    },
    omOpenOrders() {
        this.pos.showScreen("TicketScreen");
    },
});
