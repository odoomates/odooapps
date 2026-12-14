import { ProductCard } from "@point_of_sale/app/components/product_card/product_card";
import { usePos } from "@point_of_sale/app/hooks/pos_hook";
import { patch } from "@web/core/utils/patch";
import { isModernUi, uiOption } from "@om_pos_ui/app/pos_ui_utils";

patch(ProductCard.prototype, {
    setup() {
        super.setup(...arguments);
        this.pos = usePos();
    },
    get omModern() {
        return isModernUi(this.pos.config) && !this.props.isComboPopup;
    },
    get omIsFavorite() {
        return this.omModern && Boolean(this.props.product?.is_favorite);
    },
    /**
     * Unit price as the order would charge it: pricelist and fiscal position of the
     * current order, taxes shown as the POS is set to show them.
     */
    get omPrice() {
        const config = this.pos.config;
        if (this.props.isComboPopup || !uiOption(config, "om_ui_card_price")) {
            return "";
        }
        const product = this.props.product;
        try {
            const order = this.pos.getOrder();
            const opts = {
                overridedValues: {
                    pricelist: order?.pricelist_id,
                    fiscalPosition: order?.fiscal_position_id,
                },
            };
            const details = product.isCombo?.()
                ? product.getComboTaxDetails(opts)
                : product.getTaxDetails(opts);
            if (!details) {
                return "";
            }
            const price =
                config.iface_tax_included === "total"
                    ? details.total_included
                    : details.total_excluded;
            return this.env.utils.formatCurrency(price);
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
            this.props.isComboPopup ||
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
