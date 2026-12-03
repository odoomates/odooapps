import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component } from "@odoo/owl";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { KanbanRenderer } from "@web/views/kanban/kanban_renderer";
import { listView } from "@web/views/list/list_view";
import { ListController } from "@web/views/list/list_controller";
import { ListRenderer } from "@web/views/list/list_renderer";

/**
 * The stores (connections) of a connector: the empty screen offers to set up the first store, and
 * New opens the guided wizard of the connector (Connect a Store) instead of an empty form. The
 * action comes from the server (action_connector_setup of the model), so that no view refers to
 * an action loaded later.
 */
async function openConnectorSetup(orm, actionService, resModel, onClose) {
    const action = await orm.call(resModel, "action_connector_setup", []);
    await actionService.doAction(action, { onClose });
}

export class ConnectorStoreHelper extends Component {
    static template = "om_connector_base.ConnectorStoreHelper";

    static props = {
        noContentHelp: { optional: true },
        resModel: String,
        canCreate: { type: Boolean, optional: true },
        onClose: { type: Function, optional: true },
    };

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
    }

    onClickSetup() {
        return openConnectorSetup(this.orm, this.actionService, this.props.resModel, this.props.onClose);
    }
}

export class ConnectorStoreKanbanRenderer extends KanbanRenderer {
    static template = "om_connector_base.ConnectorStoreKanbanRenderer";
    static components = { ...KanbanRenderer.components, ConnectorStoreHelper };

    reloadStores() {
        return this.props.list.load();
    }
}

export class ConnectorStoreKanbanController extends KanbanController {
    setup() {
        super.setup();
        this.orm = useService("orm");
    }

    async createRecord() {
        await openConnectorSetup(this.orm, this.actionService, this.props.resModel, () => this.model.load());
    }
}

export class ConnectorStoreListRenderer extends ListRenderer {
    static template = "om_connector_base.ConnectorStoreListRenderer";
    static components = { ...ListRenderer.components, ConnectorStoreHelper };

    reloadStores() {
        return this.props.list.load();
    }
}

export class ConnectorStoreListController extends ListController {
    setup() {
        super.setup();
        this.orm = useService("orm");
    }

    async createRecord() {
        await openConnectorSetup(this.orm, this.actionService, this.props.resModel, () => this.model.load());
    }
}

registry.category("views").add("om_connector_store_kanban", {
    ...kanbanView,
    Controller: ConnectorStoreKanbanController,
    Renderer: ConnectorStoreKanbanRenderer,
});

registry.category("views").add("om_connector_store_list", {
    ...listView,
    Controller: ConnectorStoreListController,
    Renderer: ConnectorStoreListRenderer,
});
