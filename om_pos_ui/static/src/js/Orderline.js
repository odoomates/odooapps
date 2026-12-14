/** @odoo-module */

import Orderline from "point_of_sale.Orderline";
import Registries from "point_of_sale.Registries";
import { isDashUi, isTouchUi, formatQty, productImageUrl, useShared } from "@om_pos_ui/js/pos_ui_utils";
import { omScanFlash } from "@om_pos_ui/js/ScanBanner";
import { omKeypad, omShowLineButtons } from "@om_pos_ui/js/ProductScreen";

/**
 * Order lines of the looks: product image and unit price (looks built on Touch &
 * Scan), quick minus, plus and remove buttons, and the flash after a scan.
 */
const OmOrderline = (Orderline) =>
    class extends Orderline {
        setup() {
            super.setup();
            this.omFlash = useShared(omScanFlash);
        }
        selectLine() {
            // Looks with a closed keypad: a tap on a line opens it.
            if (isDashUi(this.env.pos.config)) {
                omKeypad.open = true;
            }
            return super.selectLine(...arguments);
        }
        get addedClasses() {
            const classes = super.addedClasses;
            return {
                ...classes,
                "om-flash": Boolean(this.omFlash.cid) && this.omFlash.cid === this.props.line.cid,
                "om-line-has-img": Boolean(this.omImage),
            };
        }
        get omTouch() {
            return isTouchUi(this.env.pos.config);
        }
        get omDash() {
            return isDashUi(this.env.pos.config);
        }
        get omImage() {
            return this.omDash ? productImageUrl(this.props.line.get_product()) : "";
        }
        get omUnitPrice() {
            const line = this.props.line;
            const product = line.get_product();
            const unit = product && product.to_weight && line.get_unit() ? ` / ${line.get_unit().name}` : "";
            return `${this.env.pos.format_currency(line.get_unit_display_price(), "Product Price")}${unit}`;
        }
        get omQty() {
            return formatQty(this.env.pos, this.props.line.get_quantity());
        }
        get omShowButtons() {
            return omShowLineButtons(this.env.pos, this.props.line);
        }
        get omCanStep() {
            const qty = this.props.line.get_quantity();
            return !this.props.line.get_product()?.to_weight && qty > 0 && Number.isInteger(qty);
        }
        omStep(delta) {
            this.trigger("om-line-step", { line: this.props.line, delta });
        }
        omNoop() {}
        omRemove() {
            this.trigger("om-line-remove", { line: this.props.line });
        }
    };

Registries.Component.extend(Orderline, OmOrderline);

export default OmOrderline;
