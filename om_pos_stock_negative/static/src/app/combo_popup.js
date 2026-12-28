import { patch } from "@web/core/utils/patch";
import { ComboConfiguratorPopup } from "@point_of_sale/app/store/combo_configurator_popup/combo_configurator_popup";

patch(ComboConfiguratorPopup.prototype, {
    async confirm() {
        if (await this.pos.omCheckCombo(this.getSelectedComboItems())) {
            return super.confirm(...arguments);
        }
        this.props.close();
    },
});
