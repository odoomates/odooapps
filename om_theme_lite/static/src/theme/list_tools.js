/** @odoo-module **/

import { Component, useEffect, useState, useSubEnv } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { STATIC_ACTIONS_GROUP_NUMBER } from "@web/search/action_menus/action_menus";
import { CogMenu } from "@web/search/cog_menu/cog_menu";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { ListController } from "@web/views/list/list_controller";

const cogMenuRegistry = registry.category("cogMenu");
const EDIT_PREFIX = "om_theme_lite.list_edit:";

// ---------------------------------------------------------------- the view's model

/**
 * The model of the list or kanban view, for the control panel and its menus. Kanban
 * views do not pass theirs down here, so both views hand it over under a key of our
 * own, which leaves what Odoo itself reads untouched.
 */
export function viewModelOf(env) {
    return env.omViewModel || env.model;
}

patch(KanbanController.prototype, {
    setup() {
        super.setup(...arguments);
        useSubEnv({ omViewModel: this.model });
    },
});

// ---------------------------------------------------------------- expand / collapse

/**
 * Fold or unfold every group of a grouped list at once. Unfolding loads the records
 * of all groups in one go and keeps the open groups' pages, as opening each group by
 * hand would.
 */
async function toggleAllGroups(list, fold) {
    if (fold) {
        for (const group of list.groups) {
            if (!group.isFolded) {
                await group.toggle();
            }
        }
        return;
    }
    const groups = Object.fromEntries(
        Object.entries(list.config.groups || {}).map(([groupId, groupConfig]) => [
            groupId,
            { ...groupConfig, isFolded: false },
        ])
    );
    await list.model._updateConfig(list.config, { groups }, { commit: list._setData.bind(list) });
}

/**
 * Open every group of a grouped list or kanban, sub-groups included.
 */
export async function expandAllGroups(list) {
    if (!list?.isGrouped) {
        return;
    }
    await toggleAllGroups(list, false);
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
        await toggleAllGroups(list, true);
    }
}

export class GroupToggleItems extends Component {
    static template = "om_theme_lite.GroupToggleItems";
    static components = { DropdownItem };

    async expand() {
        await this.leaveEdition();
        await expandAllGroups(viewModelOf(this.env).root);
    }

    async collapse() {
        await this.leaveEdition();
        await collapseAllGroups(viewModelOf(this.env).root);
    }

    async leaveEdition() {
        // a line being edited is saved first, as Odoo does before folding a group
        const root = viewModelOf(this.env).root;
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
        isDisplayed: (env) => ["list", "kanban"].includes(env.config.viewType) &&
            Boolean(env.searchModel?.groupBy?.length || viewModelOf(env)?.root?.isGrouped),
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
        const archOnOpenFormView = this.onOpenFormView;
        const canSwitch = Boolean(
            !archEditable &&
                this.props.editable &&
                this.activeActions?.edit !== false &&
                !this.env.inDialog &&
                this.props.resModel
        );
        const key = `${EDIT_PREFIX}${this.props.resModel}:${this.env.config?.viewId || "default"}`;
        const state = useState({ editing: canSwitch && browser.localStorage.getItem(key) === "1" });
        const editing = () => state.editing;
        const openRecord = this.openRecord.bind(this);

        Object.defineProperty(this, "editable", {
            configurable: true,
            get: () => archEditable || (editing() ? "bottom" : false),
            // templates copy the component's properties into their scope (t-call
            // with a body): accept that copy, the value comes from the getter
            set: () => {},
        });
        // while editing in place a row click edits the row, so each row gets the
        // button that opens its form
        Object.defineProperty(this, "onOpenFormView", {
            configurable: true,
            get: () => (archEditable ? archOnOpenFormView : editing() ? openRecord : undefined),
            set: () => {},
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
                state.editing = next;
                if (next) {
                    browser.localStorage.setItem(key, "1");
                } else {
                    browser.localStorage.removeItem(key);
                }
            },
        };
        useSubEnv({ omListEdit: this.omListEdit, omViewModel: this.model });

        if (canSwitch) {
            useEffect(
                (isOn) => {
                    this.rootRef.el?.classList.toggle("o_om_list_editing", isOn);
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

// ---------------------------------------------------------------- actions menu

/**
 * Our items join the actions menu only where Odoo already shows it. On a phone, for
 * instance, a grouped kanban has no actions menu; it keeps having none rather than
 * get one for our items alone.
 */
const OWN_ITEMS = new Set([GroupToggleItems, ListEditToggleItem]);

patch(CogMenu.prototype, {
    get omOnlyOwnItems() {
        const items = [...(this.actionItems || []), ...(this.registryItems || [])];
        return (
            !this.props.items.print?.length &&
            items.length > 0 &&
            items.every((item) => OWN_ITEMS.has(item.Component))
        );
    },

    get hasItems() {
        return this.omOnlyOwnItems ? false : super.hasItems;
    },

    get cogItems() {
        return this.omOnlyOwnItems ? [] : super.cogItems;
    },
});
