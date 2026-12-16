import { PosConfig } from "@point_of_sale/app/models/pos_config";
import { patch } from "@web/core/utils/patch";

patch(PosConfig.prototype, {
    /** The categories shown on the kitchen screens of this Point of Sale; empty without a screen. */
    get omKitchenCategoryIds() {
        return this._om_kitchen_category_ids || [];
    },

    get hasOmKitchen() {
        return this.omKitchenCategoryIds.length > 0;
    },

    /** What is shown on a kitchen screen is sent to preparation, like what is printed there. */
    get preparationCategories() {
        const categories = super.preparationCategories;
        for (const categoryId of this.omKitchenCategoryIds) {
            categories.add(categoryId);
        }
        return categories;
    },
});
