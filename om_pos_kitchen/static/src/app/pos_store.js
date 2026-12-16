import { proxy } from "@odoo/owl";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

patch(PosStore.prototype, {
    async setup() {
        this.omKitchen = proxy({ states: {} });
        await super.setup(...arguments);
    },

    async afterProcessServerData() {
        const result = await super.afterProcessServerData(...arguments);
        if (this.config.hasOmKitchen) {
            this.data.connectWebSocket("OM_KITCHEN_STATE", this.onOmKitchenState.bind(this));
            this.data.bus.addEventListener("BUS:CONNECT", () => this.loadOmKitchenStates());
            this.loadOmKitchenStates();
        }
        return result;
    },

    // ------------------------------------------------------------------
    // From the Point of Sale to the kitchen
    // ------------------------------------------------------------------

    /**
     * Called after the kitchen printers and before the order is synchronised. With a kitchen screen the order is
     * sent even when no printer took it: there is nothing to print for these categories, or the printer failed.
     */
    updateLastOrderChangeIfNoDevice(order, opts = {}) {
        super.updateLastOrderChangeIfNoDevice(...arguments);
        if (!this.config.hasOmKitchen || !this.hasDevice(opts) || opts.cancelled) {
            return;
        }
        const changes = order.preparationChanges;
        const sent = [...changes.addedQuantity, ...changes.removedQuantity];
        if (!sent.length) {
            return;
        }
        const printed = this.config.printerCategories;
        const isForPrinter = ({ line }) =>
            line.product_id?.parentPosCategIds?.some((categoryId) => printed.has(categoryId));
        if (!opts.byPassPrint && sent.some(isForPrinter)) {
            // the printer failed: the ticket can still be printed again from the order
            order.pushLastPrints(order.getChanges());
        }
        order.updateLastOrderChange(opts);
    },

    // ------------------------------------------------------------------
    // From the kitchen to the Point of Sale
    // ------------------------------------------------------------------

    async loadOmKitchenStates() {
        try {
            this.omKitchen.states = await this.data.call("pos.config", "om_kitchen_order_states", [this.config.id]);
        } catch {
            // no connection: read again when it is back
        }
    },

    onOmKitchenState({ states, messages }) {
        for (const [orderId, state] of Object.entries(states)) {
            if (state.open) {
                this.omKitchen.states[orderId] = state;
            } else {
                delete this.omKitchen.states[orderId];
            }
        }
        for (const message of messages) {
            const dishes = message.dishes.map(
                ([quantity, name]) => `${this.formatProductQty(quantity, false)} x ${name}`
            );
            this.notification.add(dishes.join(", "), {
                title: _t("%(order)s: ready (%(screen)s)", { order: message.label, screen: message.screen }),
                type: "success",
                autocloseDelay: 10000,
            });
        }
        if (messages.length) {
            this.env.services["mail.sound_effects"]?.play("bell");
        }
    },

    /** The dishes of an order in the kitchen, as shown on its table and in the list of orders. */
    getOmKitchenState(orders) {
        const total = { open: 0, ready: 0 };
        for (const order of orders) {
            const state = this.omKitchen.states[order.id];
            total.open += state?.open || 0;
            total.ready += state?.ready || 0;
        }
        if (!total.open) {
            return null;
        }
        const isReady = total.ready >= total.open;
        const [ready, open] = [total.ready, total.open].map((qty) => this.formatProductQty(qty, false));
        return {
            isReady,
            text: total.ready && !isReady ? `${ready}/${open}` : "",
            title: isReady ? _t("Ready") : _t("In the kitchen"),
            icon: total.ready ? "check" : "restaurant",
            class: total.ready ? "text-bg-success" : "text-bg-warning",
        };
    },
});
