import { RPCError } from '@web/core/network/rpc';
import { patch } from '@web/core/utils/patch';
import { CartService } from '@website_sale/js/cart_service';

patch(CartService.prototype, {
    /**
     * Show why a subscription cannot be added to the cart. Visitors do not get error dialogs, so without
     * this the button would do nothing.
     */
    async _makeRequest() {
        try {
            return await super._makeRequest(...arguments);
        } catch (error) {
            if (error instanceof RPCError && error.exceptionName === 'odoo.exceptions.UserError') {
                this._showCartNotification({ warning: error.data.message });
                return 0;
            }
            throw error;
        }
    },
});
