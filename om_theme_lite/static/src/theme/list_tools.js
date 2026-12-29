import { Component, signal } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { useLayoutEffect, useSubEnv } from "@web/owl2/utils";
import { STATIC_ACTIONS_GROUP_NUMBER } from "@web/search/action_menus/action_menus";
import { ListController } from "@web/views/list/list_controller";

const cogMenuRegistry = registry.category("cogMenu");
const EDIT_PREFIX = "om_theme_lite.list_edit:";

// ---------------------------------------------------------------- expand / collapse

/**
 * Open every group of a grouped list or kanban, sub-groups included.
 */
export async function expandAllGroups(list) {
    if (!list?.isGrouped) {
        return;
    }
    await list._toggleAllGroups(false);
    for (const group of list.groups) {
        if (group.list?.isGrouped) {
            await expandAllGroups(group.list);
        }
    }
}

/**
 * Fold every group at the top level; what is inside them is folded with them.
 */
export async function collapseAllGroups(list) {
    if (list?.isGrouped) {
        await list._toggleAllGroups(true);
    }
}

export class GroupToggleItems extends Component {
    static template = "om_theme_lite.GroupToggleItems";
    static components = { DropdownItem };

    async expand() {
        await this.leaveEdition();
        await expandAllGroups(this.env.model.root);
    }

    async collapse() {
        await this.leaveEdition();
        await collapseAllGroups(this.env.model.root);
    }

    async leaveEdition() {
        // a line being edited is saved first, as Odoo does before folding a group
        const root = this.env.model.root;
        if (root.leaveEditMode) {
            await root.leaveEditMode();
        }
    }
}

cogMenuRegistry.add(
    "om-theme-lite-group-toggle",
    {
        Component: GroupToggleItems,
        groupNumber: STATIC_ACTIONS_GROUP_NUMBER,
        // the group-by of the search is read first: it is what changes when the user
        // groups a list, and reading it keeps the menu in step. A kanban grouped by its
        // view (default_group_by) has no group-by in the search, hence the model.
        isDisplayed: (env) =>
            ["list", "kanban"].includes(env.config.viewType) &&
            Boolean(env.searchModel?.groupBy?.length || env.model?.root?.isGrouped),
    },
    { sequence: 40 }
);

// ---------------------------------------------------------------- read / edit switch

/**
 * A list that is not editable in place can be switched to editing in place and back,
 * from the actions menu.
 *
 * Only offered where editing is allowed at all: the view does not forbid it (edit="0"),
 * the user may write on the model (the server already removes the edit right from the
 * view otherwise) and the list is not opened read-only or in a dialog. Lists that are
 * editable in place by design keep their own behaviour and get no switch. The choice
 * is remembered in the browser per model and view.
 */
patch(ListController.prototype, {
    setup() {
        super.setup(...arguments);
        const archEditable = this.editable;
        const archOpenFormView = this.hasOpenFormViewButton;
        const canSwitch = Boolean(
            !archEditable &&
                !this.props.readonly &&
                this.activeActions?.edit !== false &&
                !this.env.inDialog &&
                this.props.resModel
        );
        const key = `${EDIT_PREFIX}${this.props.resModel}:${this.env.config?.viewId || "default"}`;
        const editing = signal(canSwitch && browser.localStorage.getItem(key) === "1");

        Object.defineProperty(this, "editable", {
            configurable: true,
            get: () => archEditable || (editing() ? "bottom" : false),
        });
        // while editing in place a row click edits the row, so each row gets the
        // button that opens its form
        Object.defineProperty(this, "hasOpenFormViewButton", {
            configurable: true,
            get: () => (archEditable ? archOpenFormView : editing()),
        });

        this.omListEdit = {
            canSwitch,
            isOn: () => editing(),
            toggle: async () => {
                if (editing()) {
                    const left = await this.model.root.leaveEditMode();
                    if (!left) {
                        return;
                    }
                }
                const next = !editing();
                editing.set(next);
                if (next) {
                    browser.localStorage.setItem(key, "1");
                } else {
                    browser.localStorage.removeItem(key);
                }
            },
        };
        useSubEnv({ omListEdit: this.omListEdit });

        if (canSwitch) {
            useLayoutEffect(
                (isOn) => {
                    this.rootRef()?.classList.toggle("o_om_list_editing", isOn);
                },
                () => [editing()]
            );
        }
    },
});

export class ListEditToggleItem extends Component {
    static template = "om_theme_lite.ListEditToggleItem";
    static components = { DropdownItem };

    get isOn() {
        return this.env.omListEdit.isOn();
    }

    toggle() {
        return this.env.omListEdit.toggle();
    }
}

cogMenuRegistry.add(
    "om-theme-lite-list-edit",
    {
        Component: ListEditToggleItem,
        groupNumber: STATIC_ACTIONS_GROUP_NUMBER,
        isDisplayed: (env) => env.config.viewType === "list" && Boolean(env.omListEdit?.canSwitch),
    },
    { sequence: 41 }
);
