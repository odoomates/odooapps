import { FeedbackScreen } from "@point_of_sale/app/screens/feedback_screen/feedback_screen";
import { patch } from "@web/core/utils/patch";
import { isTouchUi } from "@om_pos_ui/app/pos_ui_utils";

patch(FeedbackScreen.prototype, {
    get omTouch() {
        return isTouchUi(this.pos.config);
    },
});
