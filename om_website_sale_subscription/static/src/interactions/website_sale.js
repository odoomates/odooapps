import { patch } from '@web/core/utils/patch';
import { patchDynamicContent } from '@web/public/utils';
import { WebsiteSale } from '@website_sale/interactions/website_sale';

const PLAN_INPUT = '.o_wsub_plans input[name="subscription_plan_id"]';

patch(WebsiteSale.prototype, {
    setup() {
        super.setup();
        patchDynamicContent(this.dynamicContent, {
            [PLAN_INPUT]: { 't-on-change': this.onChangeSubscriptionPlan.bind(this) },
        });
    },

    /**
     * Highlight the chosen plan and reload the prices of the product for it.
     *
     * @param {Event} ev
     */
    onChangeSubscriptionPlan(ev) {
        const parent = ev.currentTarget.closest('.js_product');
        this._highlightSubscriptionPlan(parent);
        this.triggerVariantChange(parent);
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
     * @param {Element} element
     */
    _getSubscriptionPlanParams(element) {
        const input = element.querySelector(`${PLAN_INPUT}:checked, ${PLAN_INPUT}[type="hidden"]`);
        return input ? { subscription_plan_id: parseInt(input.value) } : {};
    },

    /**
     * Send the chosen plan with the combination, to get its recurring price.
     *
     * @param {Element} product
     */
    _getOptionalCombinationInfoParam(product) {
        return {
            ...super._getOptionalCombinationInfoParam(...arguments),
            ...this._getSubscriptionPlanParams(product),
        };
    },

    /**
     * Add the chosen plan to the product sent to the cart.
     *
     * @param {HTMLFormElement} form
     */
    _updateRootProduct(form) {
        super._updateRootProduct(...arguments);
        Object.assign(this.rootProduct, this._getSubscriptionPlanParams(form));
    },

    /**
     * Update the period next to the price and the price of each plan for the selected variant.
     * The answers can arrive in another order: one for a plan that is no longer chosen is skipped.
     */
    _onChangeCombination(ev, parent, combination) {
        const plans = combination.subscription_plans;
        const chosenId = parseInt(parent.querySelector(`${PLAN_INPUT}:checked`)?.value);
        if (chosenId !== combination.subscription_plan_id && plans?.some((plan) => plan.id === chosenId)) {
            return;
        }
        super._onChangeCombination(...arguments);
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
