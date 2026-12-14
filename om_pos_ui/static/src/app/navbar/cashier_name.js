import { CashierName } from "@point_of_sale/app/components/navbar/cashier_name/cashier_name";
import { patch } from "@web/core/utils/patch";
import { isTouchUi } from "@om_pos_ui/app/pos_ui_utils";

patch(CashierName.prototype, {
    get omTouch() {
        return isTouchUi(this.pos.config);
    },
    get omName() {
        return this.pos.accessRight?.cashier?.name || "";
    },
});
