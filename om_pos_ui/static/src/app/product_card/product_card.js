/** @odoo-module */

import { ProductCard } from "@point_of_sale/app/generic_components/product_card/product_card";
import { usePos } from "@point_of_sale/app/store/pos_hook";
import { patch } from "@web/core/utils/patch";
import { isFavorite, isModernUi, isStorable, uiOption } from "@om_pos_ui/app/pos_ui_utils";

patch(ProductCard.prototype, {
    setup() {
        super.setup(...arguments);
        this.pos = usePos();
    },
    /** Product cards of the product screen; the combo choices keep the stock card. */
    get omProductScreen() {
        return Boolean(this.props.productInfo);
    },
    get omModern() {
        return isModernUi(this.pos.config) && this.omProductScreen;
    },
    get omProduct() {
        return this.pos.db.get_product_by_id(this.props.productId);
    },
    get omIsFavorite() {
        return this.omModern && isFavorite(this.omProduct);
    },
    /**
     * Unit price as the order would charge it: pricelist of the current order,
     * taxes shown as the POS is set to show them (the price of the stock card).
     */
    get omPrice() {
        if (!this.omModern || !uiOption(this.pos.config, "om_ui_card_price")) {
            return "";
        }
        return this.props.price || "";
    },
    /**
     * Quantity on hand, only for storable products and only when the POS has the
     * figure loaded: nothing is fetched for it.
     */
    get omStock() {
        const product = this.omProduct;
        if (
            !this.omModern ||
            !uiOption(this.pos.config, "om_ui_card_stock") ||
            !isStorable(product) ||
            typeof product.qty_available !== "number"
        ) {
            return false;
        }
        const out = product.qty_available <= 0;
        return {
            text: out ? "" : this.env.utils.formatProductQty(product.qty_available, false),
            out,
        };
    },
});
