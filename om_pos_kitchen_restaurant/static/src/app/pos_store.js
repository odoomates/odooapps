import { PosStore } from "@point_of_sale/app/services/pos_store";
import { patch } from "@web/core/utils/patch";

patch(PosStore.prototype, {
    async setup() {
        // dishes of a split bill: old and new preparation lines, until the new ones are on the server
        this.omKitchenPrepPairs = [];
        await super.setup(...arguments);
    },

    /** The kitchen waits for the course: tell it, also without a printer. The waiter does not wait for the server. */
    async fireCourse(course) {
        const result = await super.fireCourse(...arguments);
        if (this.config.hasOmKitchen) {
            const order = course.order_id;
            this.addPendingOrder([order.id]);
            this.syncAllOrders({ orders: [order] });
        }
        return result;
    },

    getSyncAllOrdersContext() {
        const context = super.getSyncAllOrdersContext(...arguments);
        if (this.omKitchenPrepPairs.length) {
            const prepLines = this.models["pos.prep.line"];
            this.omKitchenPrepPairs = this.omKitchenPrepPairs.filter(([, uuid]) => {
                const prepLine = prepLines.getBy("uuid", uuid);
                return prepLine && !prepLine.isSynced;
            });
            if (this.omKitchenPrepPairs.length) {
                context.om_kitchen_prep_pairs = this.omKitchenPrepPairs;
            }
        }
        return context;
    },
});
