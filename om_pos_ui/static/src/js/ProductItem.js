/** @odoo-module */

import ProductItem from "point_of_sale.ProductItem";
import Registries from "point_of_sale.Registries";
import { formatQty, isFavorite, isModernUi, isStorable, uiOption } from "@om_pos_ui/js/pos_ui_utils";

const OmProductItem = (ProductItem) =>
    class extends ProductItem {
        get omModern() {
            return isModernUi(this.env.pos.config);
        }
        get omHasImage() {
            return Boolean(this.props.product.om_has_image);
        }
        get omIsFavorite() {
            return this.omModern && isFavorite(this.props.product);
        }
        /**
         * Unit price as the order would charge it: pricelist of the current order,
         * taxes shown as the POS is set to show them (the price of the stock card).
         */
        get omPrice() {
            if (!this.omModern || !uiOption(this.env.pos.config, "om_ui_card_price")) {
                return "";
            }
            return this.price;
        }
        /**
         * Quantity on hand, only for storable products and only when the POS has the
         * figure loaded: nothing is fetched for it.
         */
        get omStock() {
            const product = this.props.product;
            if (
                !this.omModern ||
                !uiOption(this.env.pos.config, "om_ui_card_stock") ||
                !isStorable(product) ||
                typeof product.qty_available !== "number"
            ) {
                return false;
            }
            const out = product.qty_available <= 0;
            return { text: out ? "" : formatQty(this.env.pos, product.qty_available), out };
        }
    };

Registries.Component.extend(ProductItem, OmProductItem);

export default OmProductItem;
