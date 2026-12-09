/** @odoo-module **/

import { browser } from "@web/core/browser/browser";
import { DropdownItem } from "@web/core/dropdown/dropdown_item";
import FavoriteMenu from "web.FavoriteMenu";
import KanbanController from "web.KanbanController";
import ListController from "web.ListController";
import ListView from "web.ListView";

const { Component } = owl;

// the Favorites menu is where this version of the web client puts the tools of a
// list or kanban view (import, add to dashboard...); our items join them there
const OWN_GROUP = 40;
const EDIT_PREFIX = "om_theme_lite.list_edit:";

/** Where the edit in place choice of a list is remembered in the browser. */
export function listEditKey(model, viewId) {
    return `${EDIT_PREFIX}${model}:${viewId || "default"}`;
}

function isActWindow(env) {
    return Boolean(env.action && env.action.type === "ir.actions.act_window");
}

/** Whether the list or kanban of this control panel shows groups. */
function isGrouped(env) {
    if (!env.view || !["list", "kanban"].includes(env.view.type)) {
        return false;
    }
    let groupBy = [];
    try {
        groupBy = (env.searchModel && env.searchModel.get("groupBy")) || [];
    } catch {
        groupBy = [];
    }
    // a kanban grouped by its view (default_group_by) has no group-by in the search
    return Boolean(
        groupBy.length || (env.view.type === "kanban" && env.view.arch.attrs.default_group_by)
    );
}

/**
 * The menu items act on the view: they ask its controller through an event, which
 * the control panel hands over to it. The Favorites menu does not close on its own
 * when one of its tools is picked, so it is closed the way the user would.
 */
class ListToolItem extends Component {
    run(eventName) {
        const toggler = this.el && this.el.closest(".o_favorite_menu");
        this.trigger(eventName);
        const button = toggler && toggler.querySelector(":scope > .dropdown-toggle");
        if (button && toggler.classList.contains("show")) {
            button.click();
        }
    }
}
ListToolItem.components = { DropdownItem };
ListToolItem.props = {};

// ---------------------------------------------------------------- expand / collapse

export class ExpandAllItem extends ListToolItem {
    static shouldBeDisplayed(env) {
        return isGrouped(env);
    }
}
ExpandAllItem.template = "om_theme_lite.ExpandAllItem";
ExpandAllItem.groupNumber = OWN_GROUP;

export class CollapseAllItem extends ListToolItem {
    static shouldBeDisplayed(env) {
        return isGrouped(env);
    }
}
CollapseAllItem.template = "om_theme_lite.CollapseAllItem";
CollapseAllItem.groupNumber = OWN_GROUP;

FavoriteMenu.registry.add("om-theme-lite-expand-all", ExpandAllItem, 40);
FavoriteMenu.registry.add("om-theme-lite-collapse-all", CollapseAllItem, 41);

/**
 * Open (or close) every group of the view, sub-groups included. The groups of one
 * level are loaded together, and the view is drawn once at the end.
 */
async function toggleAllGroups(model, handle, open) {
    const groups = model.get(handle, { raw: true }).data || [];
    const toToggle = groups.filter((group) => group.type === "list" && Boolean(group.isOpen) !== open);
    await Promise.all(toToggle.map((group) => model.toggleGroup(group.id)));
    if (open) {
        for (const group of model.get(handle, { raw: true }).data || []) {
            if (group.type === "list" && group.groupedBy && group.groupedBy.length) {
                await toggleAllGroups(model, group.id, open);
            }
        }
    }
}

/**
 * The handlers are registered on each controller as it is created rather than in
 * custom_events: views of other modules extend those controllers with a copy of
 * custom_events made before this file is loaded.
 */
const viewToolsMethods = {
    _omListenToViewTools() {
        this.on("om_expand_all", this, this._onOmExpandAll);
        this.on("om_collapse_all", this, this._onOmCollapseAll);
        this.on("om_soft_refresh", this, this._onOmSoftRefresh);
    },

    /**
     * Auto refresh and server requests (refresh_button.js): the view reloads with
     * what is on screen now - the page, the open groups - unless a line is being
     * edited or records are selected.
     */
    _onOmSoftRefresh(ev) {
        ev.stopPropagation();
        const busy =
            (this.renderer.getEditableRecordID && this.renderer.getEditableRecordID()) ||
            (this.selectedRecords && this.selectedRecords.length) ||
            this.isDomainSelected;
        if (!busy) {
            this.reload();
        }
    },

    async _onOmExpandAll(ev) {
        ev.stopPropagation();
        await this._omToggleAllGroups(true);
    },

    async _onOmCollapseAll(ev) {
        ev.stopPropagation();
        await this._omToggleAllGroups(false);
    },

    async _omToggleAllGroups(open) {
        const state = this.model.get(this.handle, { raw: true });
        if (!state.groupedBy || !state.groupedBy.length || !(await this._omLeaveEdition())) {
            return;
        }
        // folding only touches the top level: what is inside goes with it
        await toggleAllGroups(this.model, this.handle, open);
        await this.update({}, { keepSelection: true, reload: false });
    },

    /** A line being edited is saved first, as Odoo does before leaving a list. */
    async _omLeaveEdition() {
        if (this.renderer.getEditableRecordID && this.renderer.getEditableRecordID()) {
            try {
                await this.renderer.unselectRow();
            } catch {
                return false;
            }
        }
        return true;
    },
};

KanbanController.include({
    ...viewToolsMethods,

    init() {
        this._super(...arguments);
        this._omListenToViewTools();
    },
});

// ---------------------------------------------------------------- read / edit switch

/**
 * A list that is not editable in place can be switched to editing in place and back,
 * from the Favorites menu.
 *
 * Only offered where editing is allowed at all: the view does not forbid it (edit="0"),
 * the user may write on the model (the server already removes the edit right from the
 * view otherwise) and the list is opened by a window action, not read-only or in a
 * dialog. Lists that are editable in place by design keep their own behaviour and get
 * no switch. The choice is remembered in the browser per model and view.
 */
function editAllowedByArch(arch) {
    const { edit, editable } = arch.attrs;
    if (editable) {
        return false;
    }
    try {
        return !edit || Boolean(JSON.parse(edit));
    } catch {
        return true;
    }
}

ListView.include({
    init(viewInfo, params) {
        this._super(...arguments);
        const canSwitch = Boolean(
            editAllowedByArch(this.arch) &&
                !params.readonly &&
                this.controllerParams.activeActions.edit &&
                params.action &&
                params.action.type === "ir.actions.act_window" &&
                this.controllerParams.modelName
        );
        this.controllerParams.omEditKey = canSwitch
            ? listEditKey(this.controllerParams.modelName, this.fieldsView.view_id)
            : false;
    },
});

ListController.include({
    ...viewToolsMethods,

    init(parent, model, renderer, params) {
        this._super(...arguments);
        this._omListenToViewTools();
        this.on("om_list_edit_toggle", this, this._onOmListEditToggle);
        this.omEditKey = params.omEditKey || false;
        if (this.omEditKey && browser.localStorage.getItem(this.omEditKey) === "1") {
            this._omApplyEditable(true);
        }
    },

    start() {
        return this._super(...arguments).then((result) => {
            this._omMarkEditing();
            return result;
        });
    },

    _omApplyEditable(on) {
        const editable = on ? "bottom" : false;
        this.editable = editable;
        this.renderer.editable = editable;
        this.renderer.addCreateLineInGroups = Boolean(editable && this.activeActions.create);
    },

    _omMarkEditing() {
        if (this.omEditKey && this.renderer.el) {
            this.renderer.el.classList.toggle("o_om_list_editing", Boolean(this.editable));
        }
    },

    async _onOmListEditToggle(ev) {
        ev.stopPropagation();
        if (!this.omEditKey) {
            return;
        }
        const next = !this.editable;
        if (!next && !(await this._omLeaveEdition())) {
            return;
        }
        this._omApplyEditable(next);
        if (next) {
            browser.localStorage.setItem(this.omEditKey, "1");
        } else {
            browser.localStorage.removeItem(this.omEditKey);
        }
        await this.update({}, { keepSelection: true, reload: false });
        this._omMarkEditing();
    },
});

export class ListEditToggleItem extends ListToolItem {
    get isOn() {
        const { view } = this.env;
        return browser.localStorage.getItem(listEditKey(view.model, view.view_id)) === "1";
    }

    static shouldBeDisplayed(env) {
        return Boolean(
            env.view &&
                env.view.type === "list" &&
                isActWindow(env) &&
                editAllowedByArch(env.view.arch)
        );
    }
}
ListEditToggleItem.template = "om_theme_lite.ListEditToggleItem";
ListEditToggleItem.groupNumber = OWN_GROUP;

FavoriteMenu.registry.add("om-theme-lite-list-edit", ListEditToggleItem, 42);
