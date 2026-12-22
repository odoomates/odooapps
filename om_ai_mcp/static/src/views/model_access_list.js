/** @odoo-module **/
import { onWillStart } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { ListController } from "@web/views/list/list_controller";
import { listView } from "@web/views/list/list_view";

/** Model Permissions list: the Add Models button is shown without a selection. */
export class OmMcpModelAccessListController extends ListController {
    setup() {
        super.setup();
        this.user = useService("user");
        onWillStart(async () => {
            this.canAddModels = await this.user.hasGroup("base.group_erp_manager");
        });
    }

    async onClickAddModels() {
        await this.actionService.doAction("om_ai_mcp.om_mcp_model_access_wizard_action", {
            onClose: () => this.model.load(),
        });
    }
}

registry.category("views").add("om_mcp_model_access_list", {
    ...listView,
    Controller: OmMcpModelAccessListController,
    buttonTemplate: "om_ai_mcp.ModelAccessListView.Buttons",
});
