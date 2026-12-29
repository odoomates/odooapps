import { WebsiteSale } from '@website_sale/js/website_sale';
import '@website_sale/js/website_sale_configurators';
import wSaleUtils from '@website_sale/js/website_sale_utils';

const PLAN_INPUT = '.o_wsub_plans input[name="subscription_plan_id"]';

WebsiteSale.include({
    events: Object.assign({}, WebsiteSale.prototype.events, {
        [`change ${PLAN_INPUT}`]: '_onChangeSubscriptionPlan',
    }),

    /**
     * Highlight the chosen plan and reload the prices of the product for it.
     *
     * @private
     * @param {Event} ev
     */
    _onChangeSubscriptionPlan(ev) {
        const parent = ev.currentTarget.closest('.js_product');
        this._highlightSubscriptionPlan(parent);
        this.triggerVariantChange($(parent));
    },

    _highlightSubscriptionPlan(parent) {
        parent.querySelectorAll('.o_wsub_plan').forEach((label) => {
            const checked = label.querySelector('input').checked;
            label.classList.toggle('active', checked);
            label.classList.toggle('border-primary', checked);
            label.classList.toggle('bg-primary-subtle', checked);
            label.classList.toggle('text-primary-emphasis', checked);
        });
    },

    /**
     * Return the plan chosen on the product page, for subscription products.
     *
     * @private
     * @param {Element} element
     */
    _getSubscriptionPlanParams(element) {
        const input = element?.querySelector(`${PLAN_INPUT}:checked, ${PLAN_INPUT}[type="hidden"]`);
        return input ? { subscription_plan_id: parseInt(input.value) } : {};
    },

    /**
     * Send the chosen plan with the combination, to get its recurring price.
     *
     * @override
     */
    _getOptionalCombinationInfoParam($product) {
        return {
            ...this._super(...arguments),
            ...this._getSubscriptionPlanParams($product[0]),
        };
    },

    /**
     * Add the chosen plan to the product sent to the cart.
     *
     * @override
     */
    _updateRootProduct($form) {
        this._super(...arguments);
        Object.assign(this.rootProduct, this._getSubscriptionPlanParams($form[0]));
    },

    _getAdditionalDialogProps() {
        return { ...this._super(...arguments), ...this._getRootProductPlan() };
    },

    _getAdditionalRpcParams() {
        return { ...this._super(...arguments), ...this._getRootProductPlan() };
    },

    _getRootProductPlan() {
        const planId = this.rootProduct?.subscription_plan_id;
        return planId ? { subscription_plan_id: planId } : {};
    },

    /**
     * Show why a subscription is not added to the cart, instead of opening the cart.
     *
     * @override
     */
    _onConfigured(options, values) {
        if (values.subscription_refused) {
            wSaleUtils.showCartNotification(this.call.bind(this), values.notification_info);
            return;
        }
        return this._super(...arguments);
    },

    /**
     * Update the period next to the price and the price of each plan for the selected variant.
     * The answers can arrive in another order: one for a plan that is no longer chosen is skipped.
     *
     * @override
     */
    _onChangeCombination(ev, $parent, combination) {
        const parent = $parent[0];
        const plans = combination.subscription_plans;
        const chosenId = parseInt(parent.querySelector(`${PLAN_INPUT}:checked`)?.value);
        if (chosenId !== combination.subscription_plan_id && plans?.some((plan) => plan.id === chosenId)) {
            return;
        }
        this._super(...arguments);
        const period = parent.querySelector('.o_wsub_period');
        if (period) {
            period.classList.toggle('d-none', !combination.subscription_period);
            period.querySelector('.o_wsub_period_label').textContent =
                combination.subscription_period || '';
        }
        if (!plans) {
            return;
        }
        const planById = Object.fromEntries(plans.map((plan) => [plan.id, plan]));
        parent.querySelectorAll('.o_wsub_plan').forEach((label) => {
            const plan = planById[parseInt(label.dataset.planId)];
            label.classList.toggle('d-none', !plan);
            if (!plan) {
                return;
            }
            const price = label.querySelector('.o_wsub_plan_price .oe_currency_value');
            if (price) {
                price.textContent = this._priceToStr(plan.price, combination.currency_precision);
            }
            label.querySelector('input').checked = plan.id === combination.subscription_plan_id;
        });
        this._highlightSubscriptionPlan(parent);
    },
});
