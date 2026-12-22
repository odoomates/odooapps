/** @odoo-module **/

import { Component, onWillStart, useState } from "@odoo/owl";
import { CheckBox } from "@web/core/checkbox/checkbox";
import { _t } from "@web/core/l10n/translation";
import { x2ManyCommands } from "@web/core/orm_service";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useRecordObserver } from "@web/model/relational_model/utils";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { MenuPanel } from "./menu_panel";
import { MissingAccess } from "./missing_access";

const MODEL = "om.access.profile";

/** Odoo 17 keeps applyCommands private: do what its linkTo() does, with a list of commands. */
function applyCommands(list, commands) {
    return list.model.mutex.exec(async () => {
        await list._applyCommands(commands);
        await list._onUpdate();
    });
}

/**
 * The Menus & Apps tab: the real menu tree of the database, where a profile is
 * configured. A ticked menu is shown, an unticked one is hidden with its whole
 * branch; clicking a menu opens its settings beside the tree (MenuPanel).
 *
 * The field stays a plain many2many of the hidden menus, and only the topmost
 * hidden menu of a branch is kept in it: the engine hides the children of a
 * hidden menu on its own. The panel writes its changes through the server.
 *
 * Under a menu that opens data come the reports and Action menu entries of
 * that data, each with its box: they are hidden through the server too.
 */
export class MenuTreeField extends Component {
    static template = "om_access_manager.MenuTreeField";
    static components = { CheckBox, MenuPanel, MissingAccess };
    static props = { ...standardFieldProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.state = useState({
            expanded: {},
            search: "",
            onlyRestricted: false,
            selected: null,
            panel: null,
            tree: { menu_rules: {}, models: {}, apps: {}, hidden_prints: [] },
            busy: false,
            appAccess: {},
        });
        // the apps the users of the profile can open follow its users, saved or not
        this.membersKey = null;
        useRecordObserver((record) => {
            const users = record.data.user_ids;
            const key = users ? users.currentIds.join(",") : "";
            if (key !== this.membersKey) {
                this.membersKey = key;
                return this.loadAppAccess(users ? users.currentIds : []);
            }
        });
        this.menus = {};
        this.children = {};
        this.roots = [];
        onWillStart(async () => {
            const menus = await this.orm.call(MODEL, "om_menu_tree", []);
            for (const menu of menus) {
                this.menus[menu.id] = menu;
                (this.children[menu.parent_id] ||= []).push(menu.id);
            }
            this.roots = menus.filter((menu) => !menu.parent_id).map((menu) => menu.id);
            this.prints = await this.orm.call(MODEL, "om_tree_prints", []);
            await this.loadTreeState();
        });
    }

    get record() {
        return this.props.record;
    }

    get hiddenIds() {
        return new Set(this.record.data[this.props.name].currentIds);
    }

    async loadTreeState() {
        const resId = this.record.resId;
        this.state.tree = resId
            ? await this.orm.call(MODEL, "om_tree_state", [[resId]])
            : { menu_rules: {}, models: {}, apps: {}, hidden_prints: [] };
    }

    async loadAppAccess(userIds) {
        const ids = this.record.resId ? [this.record.resId] : [];
        this.state.appAccess = await this.orm.call(MODEL, "om_app_access", [ids, userIds]);
    }

    get grantedIds() {
        const granted = this.record.data.granted_group_ids;
        return new Set(granted ? granted.currentIds : []);
    }

    /** An app that some user of the profile cannot open, and that the
     * profile does not give: shown unticked, ticking it gives it. */
    notGiven(menuId) {
        const info = this.state.appAccess[menuId];
        if (!info || info.open) {
            return false;
        }
        const granted = this.grantedIds;
        return !info.gate_ids.some((id) => granted.has(id));
    }

    /** Why the users do not see a menu: its app, the users who cannot open it, what would give it. */
    missingAccess(menuId) {
        const rootId = this.ancestors(menuId).pop() || menuId;
        if (!this.notGiven(rootId)) {
            return undefined;
        }
        const { missing, grant } = this.state.appAccess[rootId];
        return { rootId, app: this.menus[rootId].name, users: missing.map((user) => user.name), group: grant.name };
    }

    /** The apps set up in the profile that its users cannot open. The data of an app they do open does not count. */
    get unopenedApps() {
        const { menu_rules: rules, models, apps } = this.state.tree;
        const opened = new Set();
        const candidates = [];
        for (const rootId of this.roots) {
            const ids = [rootId, ...this.descendants(rootId)];
            if (this.notGiven(rootId)) {
                candidates.push([rootId, ids]);
            } else {
                ids.forEach((id) => opened.add(this.menus[id].model));
            }
        }
        const isSet = (id) => {
            const model = this.menus[id].model;
            return rules[id] || apps?.[id] || (model && !opened.has(model) && models[model]?.source === "data");
        };
        return candidates
            .filter(([rootId, ids]) => !this.hiddenIds.has(rootId) && ids.some(isSet))
            .map(([rootId]) => this.missingAccess(rootId));
    }

    /** Give the app through the profile (Grants Them): it goes with the profile. */
    async giveInProfile(access) {
        const grant = this.state.appAccess[access.rootId].grant;
        await applyCommands(this.record.data.granted_group_ids, [
            [x2ManyCommands.LINK, grant.id, { id: grant.id, display_name: grant.name }],
        ]);
        await this.afterGiving();
    }

    /** Give the app on the form of the users: they keep it without the profile. */
    async giveToUsers(access) {
        if (this.state.busy || !(await this.ensureSaved())) {
            return;
        }
        this.state.busy = true;
        try {
            const userIds = this.record.data.user_ids.currentIds;
            await this.orm.call(MODEL, "om_give_app_to_users", [[this.record.resId], access.rootId, userIds]);
            await this.record.load();
        } finally {
            this.state.busy = false;
        }
        await this.afterGiving();
    }

    async afterGiving() {
        if (await this.ensureSaved()) {
            await this.loadAppAccess(this.record.data.user_ids.currentIds);
            if (this.state.selected) {
                await this.select(this.state.selected);
            }
        }
    }

    ancestors(menuId) {
        const result = [];
        let parentId = this.menus[menuId]?.parent_id;
        while (parentId) {
            result.push(parentId);
            parentId = this.menus[parentId]?.parent_id;
        }
        return result;
    }

    descendants(menuId) {
        const result = [];
        const stack = [...(this.children[menuId] || [])];
        while (stack.length) {
            const id = stack.pop();
            result.push(id);
            stack.push(...(this.children[id] || []));
        }
        return result;
    }

    /** What is restricted on a menu itself: its rule, and on its data. */
    marks(menuId) {
        const marks = [];
        const menu = this.menus[menuId];
        const rule = this.state.tree.menu_rules[menuId];
        if (rule) {
            const rights = ["perm_read", "perm_create", "perm_write", "perm_unlink"].filter((name) => !rule[name]);
            marks.push({ icon: "sitemap", title: rights.length || rule.records !== "all"
                ? _t("Restricts everything below") : _t("Set for everything below") });
        }
        if (this.state.tree.granted_apps?.includes(menuId)) {
            marks.push({ icon: "key", title: _t("Opens the app to its users") });
        }
        if (this.state.tree.apps?.[menuId]) {
            marks.push({ icon: "list-ul", title: _t("Only some records allowed in this app") });
        }
        const data = menu.model && this.state.tree.models[menu.model];
        if (data) {
            if (data.grants_more) {
                marks.push({ icon: "unlock text-danger", title: _t("Gives more than Odoo") });
            }
            if (data.rights.some((right) => !right)) {
                marks.push({ icon: "lock", title: data.rights[0]
                    ? _t("Some rights removed") : _t("No access to the data") });
            }
            if (data.records !== "all") {
                marks.push({ icon: "filter", title: _t("Only some records") });
            }
            if (data.fields || data.elements) {
                marks.push({ icon: "eye-slash", title: _t("Fields, tabs or filters hidden") });
            }
            if (data.buttons) {
                marks.push({ icon: "hand-pointer-o", title: _t("Buttons hidden or blocked") });
            }
            if (data.print) {
                marks.push({ icon: "print", title: _t("Reports or actions hidden") });
            }
            if (data.switches) {
                marks.push({ icon: "toggle-off", title: _t("Restrictions on") });
            }
        }
        return marks;
    }

    printsOf(menuId) {
        const model = this.menus[menuId].model;
        return (model && this.prints[model]) || [];
    }

    printKey(entry) {
        return `${entry.type},${entry.id}`;
    }

    /** The report and action rows to show under a menu: all of them when
     * unfolded, else those the search or the "only restricted" filter keeps. */
    shownPrints(menuId, search, filtering) {
        const hidden = new Set(this.state.tree.hidden_prints);
        return this.printsOf(menuId).filter((entry) => {
            if (!filtering) {
                return true;
            }
            const isHidden = hidden.has(this.printKey(entry));
            return (!search || entry.label.toLowerCase().includes(search))
                && (!this.state.onlyRestricted || isHidden);
        });
    }

    /** Read only, by the setting that counts: for a menu with others below it the closest
     * rule, for one without the rights on its data. */
    isReadOnly(menuId) {
        let rights;
        if (this.children[menuId]) {
            const rules = this.state.tree.menu_rules;
            const closest = [menuId, ...this.ancestors(menuId)].find((id) => rules[id]);
            const rule = closest && rules[closest];
            rights = rule && [rule.perm_read, rule.perm_create, rule.perm_write, rule.perm_unlink];
        } else {
            rights = this.state.tree.models[this.menus[menuId].model]?.rights;
        }
        return Boolean(rights && rights[0] && !rights[1] && !rights[2] && !rights[3]);
    }

    readOnlyTitle(readOnly) {
        return readOnly
            ? _t("Read only: they open it, but create, change and delete nothing. Click to allow changes.")
            : _t("Make it read only: they open it, but create, change and delete nothing.");
    }

    restricted(menuId, hidden) {
        return hidden.has(menuId) || this.marks(menuId).length > 0;
    }

    matches(menuId, search, hidden) {
        const menu = this.menus[menuId];
        const own = (!search || menu.name.toLowerCase().includes(search)
            || (menu.model_label || "").toLowerCase().includes(search))
            && (!this.state.onlyRestricted || this.restricted(menuId, hidden));
        return own || this.shownPrints(menuId, search, true).length > 0
            || (this.children[menuId] || []).some((id) => this.matches(id, search, hidden));
    }

    /**
     * The rows on screen, depth first. A search, or the "only restricted"
     * filter, shows every branch holding a match, unfolded.
     */
    get rows() {
        const hidden = this.hiddenIds;
        const search = this.state.search.trim().toLowerCase();
        const filtering = Boolean(search) || this.state.onlyRestricted;
        const rows = [];
        const walk = (menuId, depth, parentHidden) => {
            if (filtering && !this.matches(menuId, search, hidden)) {
                return;
            }
            const menu = this.menus[menuId];
            const descendants = this.descendants(menuId);
            const isHidden = parentHidden || hidden.has(menuId);
            const prints = this.printsOf(menuId);
            const hasChildren = Boolean(this.children[menuId]) || prints.length > 0;
            const expanded = filtering || Boolean(this.state.expanded[menuId]);
            const notGiven = depth === 0 && !isHidden && this.notGiven(menuId);
            const canReadOnly = menu.can_read_only && !isHidden && !notGiven;
            const readOnly = canReadOnly && this.isReadOnly(menuId);
            rows.push({
                id: menuId,
                name: menu.name,
                model: menu.model_label,
                shared: menu.shared,
                depth,
                hidden: isHidden,
                notGiven,
                canReadOnly,
                readOnly,
                grant: depth === 0 ? this.state.appAccess[menuId]?.grant : null,
                parentHidden,
                partial: !isHidden && descendants.some((id) => hidden.has(id)),
                hiddenCount: descendants.filter((id) => hidden.has(id)).length,
                hasChildren,
                expanded,
                selected: this.state.selected === menuId,
                // "Read only" says it already
                marks: this.marks(menuId).filter((mark) => !(readOnly && mark.icon === "lock")),
            });
            if (hasChildren && expanded) {
                const hiddenPrints = new Set(this.state.tree.hidden_prints);
                for (const entry of this.shownPrints(menuId, search, filtering)) {
                    const key = this.printKey(entry);
                    rows.push({
                        id: `${menuId}:${key}`,
                        kind: "print",
                        entry,
                        key,
                        name: entry.label,
                        depth: depth + 1,
                        hidden: hiddenPrints.has(key),
                        icon: entry.kind === "report" ? "print" : "cog",
                    });
                }
                for (const childId of this.children[menuId] || []) {
                    walk(childId, depth + 1, isHidden);
                }
            }
        };
        for (const rootId of this.roots) {
            walk(rootId, 0, false);
        }
        return rows;
    }

    toggleExpand(menuId) {
        this.state.expanded[menuId] = !this.state.expanded[menuId];
    }

    onSearch(ev) {
        this.state.search = ev.target.value;
    }

    toggleOnlyRestricted(value) {
        this.state.onlyRestricted = value;
    }

    async toggle(menuId, shown) {
        const info = this.state.appAccess[menuId];
        const granted = this.record.data.granted_group_ids;
        if (info && granted) {
            if (shown && this.notGiven(menuId)) {
                // ticking an app its users cannot open gives it to them
                await applyCommands(granted, [
                    [x2ManyCommands.LINK, info.grant.id, { id: info.grant.id, display_name: info.grant.name }],
                ]);
            } else if (!shown) {
                // unticking an app the profile gives takes it back
                const given = info.group_ids.filter((id) => this.grantedIds.has(id));
                if (given.length) {
                    await applyCommands(granted, given.map((id) => [x2ManyCommands.UNLINK, id]));
                }
            }
        }
        const hidden = this.hiddenIds;
        const commands = [];
        if (shown) {
            if (hidden.has(menuId)) {
                commands.push([x2ManyCommands.UNLINK, menuId]);
            }
        } else {
            const menu = this.menus[menuId];
            commands.push([x2ManyCommands.LINK, menuId, { id: menuId, display_name: menu.name }]);
            // the menu now hides its whole branch: what was hidden below it is redundant
            for (const id of this.descendants(menuId)) {
                if (hidden.has(id)) {
                    commands.push([x2ManyCommands.UNLINK, id]);
                }
            }
        }
        if (commands.length) {
            return applyCommands(this.record.data[this.props.name], commands);
        }
    }

    togglePrint(entry, shown) {
        return this.writeFromTree("om_toggle_print", [entry.type, entry.id, !shown]);
    }

    setReadOnly(menuId, value) {
        return this.writeFromTree("om_set_read_only", [menuId, value]);
    }

    /** A change made on a row, written by the server; the tree and the open panel follow. */
    async writeFromTree(method, args) {
        if (this.state.busy || !(await this.ensureSaved())) {
            return;
        }
        this.state.busy = true;
        try {
            await this.orm.call(MODEL, method, [[this.record.resId], ...args]);
            await this.record.load();
            await this.loadTreeState();
            if (this.state.panel) {
                this.state.panel = await this.orm.call(
                    MODEL, "om_menu_panel", [[this.record.resId], this.state.selected]
                );
            }
        } finally {
            this.state.busy = false;
        }
    }

    hiddenLabel(count) {
        return count === 1 ? _t("1 hidden") : _t("%s hidden", count);
    }

    // the panel

    /** The panel writes through the server: the profile must exist and hold
     * the changes made on the form first. */
    async ensureSaved() {
        if (this.record.isNew || (await this.record.isDirty())) {
            const saved = await this.record.save();
            if (!saved) {
                return false;
            }
        }
        return Boolean(this.record.resId);
    }

    /** A click anywhere on a row opens its settings, but on its box or its arrow. */
    onRowClick(menuId, ev) {
        if (ev.target.closest(".form-check, .o_om_menu_tree_caret, .o_om_menu_tree_name, .o_om_read_only, input, a")) {
            return;
        }
        return this.select(menuId);
    }

    async select(menuId) {
        this.state.selected = menuId;
        if (!(await this.ensureSaved())) {
            this.state.panel = null;
            return;
        }
        this.state.panel = await this.orm.call(MODEL, "om_menu_panel", [[this.record.resId], menuId]);
        if (window.innerWidth < 768) {
            // on a phone the panel sits above the tree
            document.querySelector(".o_om_menu_tree_panel")?.scrollIntoView({ block: "start" });
        }
    }

    async apply(change) {
        if (this.state.busy || !(await this.ensureSaved())) {
            return;
        }
        this.state.busy = true;
        try {
            this.state.panel = await this.orm.call(
                MODEL, "om_menu_panel_set", [[this.record.resId], this.state.selected, change]
            );
            // the other tabs show the same lines
            await this.record.load();
            await this.loadTreeState();
        } finally {
            this.state.busy = false;
        }
    }

    async openRule() {
        await this.apply({ kind: "data_line" });
        const lineId = this.state.panel?.line_id;
        if (!lineId) {
            return;
        }
        const action = await this.orm.call("om.access.profile.model", "action_open_rule", [[lineId]]);
        await this.action.doAction(action, {
            // a rule left at full access goes, as everywhere in the panel
            onClose: () => this.apply({ kind: "data_rights" }),
        });
    }
}

export const menuTreeField = {
    component: MenuTreeField,
    displayName: _t("Menu Tree"),
    supportedTypes: ["many2many"],
    relatedFields: () => [{ name: "display_name", type: "char" }],
    isEmpty: () => false,
};

registry.category("fields").add("om_access_menu_tree", menuTreeField);
