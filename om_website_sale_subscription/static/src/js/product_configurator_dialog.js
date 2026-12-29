import { ProductConfiguratorDialog } from '@sale/js/product_configurator_dialog/product_configurator_dialog';
import { patch } from '@web/core/utils/patch';

patch(ProductConfiguratorDialog, {
    props: {
        ...ProductConfiguratorDialog.props,
        subscription_plan_id: { type: Number, optional: true },
    },
});

patch(ProductConfiguratorDialog.prototype, {
    /**
     * Show the price of the plan chosen on the product page.
     */
    _getAdditionalRpcParams() {
        const params = super._getAdditionalRpcParams();
        if (this.props.subscription_plan_id) {
            params.subscription_plan_id = this.props.subscription_plan_id;
        }
        return params;
    },
});
