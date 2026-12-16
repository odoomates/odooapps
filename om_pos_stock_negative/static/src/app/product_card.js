import { patch } from "@web/core/utils/patch";
import { usePos } from "@point_of_sale/app/hooks/pos_hook";
import { ProductCard } from "@point_of_sale/app/components/product_card/product_card";
import { ProductInfoPopup } from "@point_of_sale/app/components/popups/product_info_popup/product_info_popup";

patch(ProductCard.prototype, {
    setup() {
        super.setup(...arguments);
        this.omPos = usePos();
    },

    get omOnHand() {
        // `omStock` is the figure the Odoo Mates POS interface already shows on the card.
        if (!this.omPos.config.om_negative_show_stock || this.omStock) {
            return null;
        }
        const quantity = this.omPos.omGetProductStock(this.props.product);
        return quantity === null
            ? null
            : { text: this.omPos.omFormatQuantity(quantity), isEmpty: quantity <= 0 };
    },
});

patch(ProductInfoPopup.prototype, {
    get omOnHand() {
        const quantity = this.pos.omGetProductStock(this.props.productTemplate);
        return quantity === null
            ? null
            : {
                  text: this.pos.omFormatQuantity(quantity),
                  location: this.pos.omStock.location,
                  isEmpty: quantity <= 0,
                  unit: this.props.productTemplate.uom_id?.name,
              };
    },
});
