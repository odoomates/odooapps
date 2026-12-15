import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";
import { ListController } from "@web/views/list/list_controller";
import { listView } from "@web/views/list/list_view";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { kanbanView } from "@web/views/kanban/kanban_view";

function assetDeleteMessage() {
    return _t(
        "Unposted depreciation entries will also be deleted. Deleting an asset linked to a posted invoice may create a discrepancy between the accounting records and the asset register. Continue?"
    );
}

class AssetFormController extends FormController {
    get deleteConfirmationDialogProps() {
        return {
            ...super.deleteConfirmationDialogProps,
            title: _t("Delete Assets"),
            body: assetDeleteMessage(),
            cancelLabel: _t("Cancel"),
        };
    }
}

class AssetListController extends ListController {
    get deleteConfirmationDialogProps() {
        return {
            ...super.deleteConfirmationDialogProps,
            title: _t("Delete Assets"),
            body: assetDeleteMessage(),
            cancelLabel: _t("Cancel"),
        };
    }
}

class AssetKanbanController extends KanbanController {
    get deleteConfirmationDialogProps() {
        return {
            ...super.deleteConfirmationDialogProps,
            title: _t("Delete Assets"),
            body: assetDeleteMessage(),
            cancelLabel: _t("Cancel"),
        };
    }
}

registry.category("views").add("om_asset_form", {
    ...formView,
    Controller: AssetFormController,
});

registry.category("views").add("om_asset_list", {
    ...listView,
    Controller: AssetListController,
});

registry.category("views").add("om_asset_kanban", {
    ...kanbanView,
    Controller: AssetKanbanController,
});
