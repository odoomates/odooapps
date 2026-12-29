/** @odoo-module **/

import { Component, useEffect, useState, useSubEnv } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { KanbanController } from "@web/views/kanban/kanban_controller";
import { ListController } from "@web/views/list/list_controller";

// the Favorites menu is where this version of the web client puts the tools of a
// list or kanban view (import, add to dashboard...); our items join them there
const favoriteMenuRegistry = registry.category("favoriteMenu");
const OWN_GROUP = 40;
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

patch(KanbanController.prototype, "om_theme_lite.list_tools", {
    setup() {
        this._super(...arguments);
        useSubEnv({ omViewModel: this.model });
    },
});

// ---------------------------------------------------------------- expand / collapse

/**
 * Open every group of a grouped list or kanban, sub-groups included. The records of
 * all the groups opened at one level are loaded together, and the view is drawn
 * once at the end.
 */
async function unfoldAll(list) {
    const opened = list.groups.filter((group) => group.isFolded);
    for (const group of opened) {
        group.isFolded = false;
    }
    await list.model.keepLast.add(Promise.all(opened.map((group) => group.load())));
    for (const group of list.groups) {
        if (group.list?.isGrouped) {
            await unfoldAll(group.list);
        }
    }
}

export async function expandAllGroups(list) {
    if (!list?.isGrouped) {
        return;
    }
    await unfoldAll(list);
    list.model.notify();
}

/**
 * Fold every group at the top level; what is inside them is folded with them.
 */
export async function collapseAllGroups(list) {
    if (!list?.isGrouped) {
        return;
    }
    for (const group of list.groups) {
        group.isFolded = true;
    }
    list.model.notify();
}

export class GroupToggleItems extends Component {
    async expand() {
        if (await this.leaveEdition()) {
            await expandAllGroups(viewModelOf(this.env).root);
        }
    }

    async collapse() {
        if (await this.leaveEdition()) {
            await collapseAllGroups(viewModelOf(this.env).root);
        }
    }

    /** A line being edited is saved first, as Odoo does before leaving a list. */
    async leaveEdition() {
        const root = viewModelOf(this.env).root;
        if (root.editedRecord) {
            return (await root.unselectRecord(true)) !== false;
        }
        return true;
    }
}
GroupToggleItems.template = "om_theme_lite.GroupToggleItems";
GroupToggleItems.components = { DropdownItem };

favoriteMenuRegistry.add(
    "om-theme-lite-group-toggle",
    {
        Component: GroupToggleItems,
        groupNumber: OWN_GROUP,
        // the group-by of the search is read first: it is what changes when the user
        // groups a list. A kanban grouped by its view (default_group_by) has no
        // group-by in the search, hence the model.
        isDisplayed: (env) =>
            ["list", "kanban"].includes(env.config.viewType) &&
            Boolean(env.searchModel?.groupBy?.length || viewModelOf(env)?.root?.isGrouped),
    },
    { sequence: 40 }
);

// ---------------------------------------------------------------- read / edit switch

/**
 * A list that is not editable in place can be switched to editing in place and back,
 * from the Favorites menu.
 *
 * Only offered where editing is allowed at all: the view does not forbid it (edit="0"),
 * the user may write on the model (the server already removes the edit right from the
 * view otherwise) and the list is not opened read-only or in a dialog. Lists that are
 * editable in place by design keep their own behaviour and get no switch. The choice
 * is remembered in the browser per model and view.
 */
patch(ListController.prototype, "om_theme_lite.list_tools", {
    setup() {
        this._super(...arguments);
        const archEditable = this.editable;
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

        Object.defineProperty(this, "editable", {
            configurable: true,
            get: () => archEditable || (editing() ? "bottom" : false),
            // templates copy the component's properties into their scope (t-call
            // with a body): accept that copy, the value comes from the getter
            set: () => {},
        });

        this.omListEdit = {
            canSwitch,
            isOn: () => editing(),
            toggle: async () => {
                if (editing() && this.model.root.editedRecord) {
                    const left = await this.model.root.unselectRecord(true);
                    if (left === false) {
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
    get isOn() {
        return this.env.omListEdit.isOn();
    }

    toggle() {
        return this.env.omListEdit.toggle();
    }
}
ListEditToggleItem.template = "om_theme_lite.ListEditToggleItem";
ListEditToggleItem.components = { DropdownItem };

favoriteMenuRegistry.add(
    "om-theme-lite-list-edit",
    {
        Component: ListEditToggleItem,
        groupNumber: OWN_GROUP,
        isDisplayed: (env) => env.config.viewType === "list" && Boolean(env.omListEdit?.canSwitch),
    },
    { sequence: 41 }
);
