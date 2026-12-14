import { ProductCard } from "@point_of_sale/app/generic_components/product_card/product_card";
import { usePos } from "@point_of_sale/app/store/pos_hook";
import { patch } from "@web/core/utils/patch";
import { isModernUi, uiOption } from "@om_pos_ui/app/pos_ui_utils";

patch(ProductCard.prototype, {
    setup() {
        super.setup(...arguments);
        this.pos = usePos();
    },
    /** Product cards of the product screen; the combo choices keep the stock card. */
    get omProductScreen() {
        return !this.props.comboExtraPrice && Boolean(this.props.productInfo);
    },
    get omModern() {
        return isModernUi(this.pos.config) && this.omProductScreen;
    },
    get omIsFavorite() {
        return this.omModern && Boolean(this.props.product?.is_favorite);
    },
    /**
     * Unit price as the order would charge it: pricelist and fiscal position of the
     * current order, taxes shown as the POS is set to show them.
     */
    get omPrice() {
        if (!this.omProductScreen || !uiOption(this.pos.config, "om_ui_card_price")) {
            return "";
        }
        try {
            return this.env.utils.formatCurrency(this.pos.getProductPrice(this.props.product));
        } catch {
            return "";
        }
    },
    /**
     * Quantity on hand, only for storable products and only when the POS has the
     * figure loaded: nothing is fetched for it.
     */
    get omStock() {
        const product = this.props.product;
        if (
            !this.omProductScreen ||
            !uiOption(this.pos.config, "om_ui_card_stock") ||
            !product?.is_storable ||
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
