import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { ListController } from "@web/views/list/list_controller";

/** Records compared side by side at most (the compare view of the model may allow fewer). */
export const COMPARE_MAX = 10;

patch(ListController.prototype, {
    getStaticActionMenuItems() {
        return {
            ...super.getStaticActionMenuItems(...arguments),
            om_compare: {
                isAvailable: () => this.isCompareAvailable,
                sequence: 25,
                icon: "view_column",
                description: _t("Compare"),
                callback: () => this.openCompare(),
            },
        };
    },

    get isCompareAvailable() {
        const count = this.model.root.selection.length;
        return !this.model.root.isDomainSelected && count >= 2 && count <= COMPARE_MAX;
    },

    async openCompare() {
        const resIds = this.model.root.selection.map((record) => record.resId);
        const action = await this.orm.call(this.props.resModel, "action_om_compare", [resIds], {
            context: this.props.context,
        });
        await this.actionService.doAction(action);
    },
});
