import { SplitBillScreen } from "@pos_restaurant/app/screens/split_bill_screen/split_bill_screen";
import { patch } from "@web/core/utils/patch";

patch(SplitBillScreen.prototype, {
    /** The dishes that go to the new order are already in the kitchen: they must not start again there. */
    async _createNewSplitOrder() {
        const newOrder = await super._createNewSplitOrder(...arguments);
        if (this.pos.config.hasOmKitchen) {
            this.pos.omKitchenPrepPairs.push(...this.prepLinePairs);
        }
        return newOrder;
    },
});
