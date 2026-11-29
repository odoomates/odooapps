import { Component, onMounted, onPatched, onWillUnmount, signal, t } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { normalize } from "@web/core/l10n/utils/normalize";
import { user } from "@web/core/user";
import { useBus, useService } from "@web/core/utils/hooks";
import { session } from "@web/session";

const COLLAPSED_KEY = "om_theme_pro.panel_collapsed";
const WIDTH_KEY = "om_theme_pro.panel_width";
const PANEL_WIDTH = { default: 236, min: 190, max: 400 };

/**
 * The sidebar of Theme Pro: a rail with every app down the left, and beside it a panel with the
 * menus of the app that is open.
 *
 * Everything it shows comes from the menu service, which already holds the apps, their icons and
 * their whole menu tree. The one thing kept is whether the user folded the panel away, per
 * browser.
 */
export class ProSidebar extends Component {
    static template = "om_theme_pro.Sidebar";

    collapsed = signal(browser.localStorage.getItem(COLLAPSED_KEY) === "1", { type: t.boolean() });
    filter = signal("", { type: t.string() });
    // menu groups the user folded, by menu id
    folded = signal(new Set());
    // the action shown, to mark its menu as the current one
    activeActionId = signal(null);
    // apps pinned at the top of the rail by the user, by their key
    pinned = signal(Array.isArray(session.om_pro_pinned_apps) ? session.om_pro_pinned_apps : []);
    // the app whose menus float beside the rail while the panel is folded
    flyout = signal(null);
    panelWidth = signal(Number(browser.localStorage.getItem(WIDTH_KEY)) || PANEL_WIDTH.default);

    setup() {
        this.menuService = useService("menu");
        this.actionService = useService("action");
        this.ui = useService("ui");
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.flyoutTimer = null;

        useBus(this.env.bus, "ACTION_MANAGER:UI-UPDATED", () => this.syncActive());
        useBus(this.env.bus, "MENUS:APP-CHANGED", () => this.filter.set(""));
        onMounted(() => this.syncBody());
        onPatched(() => this.syncBody());
        onWillUnmount(() => document.body.classList.remove("o_pro", "o_pro_with_panel"));
    }

    // ------------------------------------------------------------------
    // state
    // ------------------------------------------------------------------

    get visible() {
        return !this.ui.isSmall;
    }

    appKey(app) {
        return app.xmlid || String(app.id);
    }

    get apps() {
        return this.menuService.getApps();
    }

    /** The pinned apps, in the order they were pinned, and the others in Odoo's order. */
    get pinnedApps() {
        const byKey = new Map(this.apps.map((app) => [this.appKey(app), app]));
        return this.pinned().map((key) => byKey.get(key)).filter(Boolean);
    }

    get otherApps() {
        const pinned = new Set(this.pinned());
        return this.apps.filter((app) => !pinned.has(this.appKey(app)));
    }

    isPinned(app) {
        return this.pinned().includes(this.appKey(app));
    }

    /** The menus of the app in the flyout, shown while the panel is folded. */
    get flyoutSections() {
        const app = this.flyout()?.app;
        return app ? this.menuService.getMenuAsTree(app.id).childrenTree || [] : [];
    }

    get currentApp() {
        return this.menuService.getCurrentApp();
    }

    get panelVisible() {
        return this.visible && !!this.currentApp && !this.collapsed();
    }

    /** The menus of the open app, filtered by the quick filter of the panel. */
    get sections() {
        const app = this.currentApp;
        if (!app) {
            return [];
        }
        const tree = this.menuService.getMenuAsTree(app.id).childrenTree || [];
        const needle = normalize(this.filter().trim());
        if (!needle) {
            return tree;
        }
        const keep = (menu) => {
            const children = (menu.childrenTree || []).map(keep).filter(Boolean);
            if (children.length) {
                return { ...menu, childrenTree: children };
            }
            return menu.actionID && normalize(menu.name).includes(needle) ? { ...menu, childrenTree: [] } : null;
        };
        return tree.map(keep).filter(Boolean);
    }

    /** The page is laid out around the sidebar: the body says how wide it is. */
    syncBody() {
        document.body.classList.toggle("o_pro", this.visible);
        document.body.classList.toggle("o_pro_with_panel", this.panelVisible);
        document.body.style.setProperty("--pro-panel-width", `${this.panelWidth()}px`);
    }

    syncActive() {
        this.activeActionId.set(this.actionService.currentController?.action?.id ?? null);
    }

    isActive(menu) {
        return !!menu.actionID && menu.actionID === this.activeActionId();
    }

    isFolded(menu) {
        return !this.filter() && this.folded().has(menu.id);
    }

    // ------------------------------------------------------------------
    // display
    // ------------------------------------------------------------------

    href(menu) {
        return menu?.actionID ? `/odoo/${menu.actionPath || "action-" + menu.actionID}` : "/odoo";
    }

    // ------------------------------------------------------------------
    // actions
    // ------------------------------------------------------------------

    /**
     * Apps and menus are real links: Ctrl, Cmd, Shift and middle click open them in a new tab as any
     * link does, a plain click stays in the page.
     */
    onLinkClick(ev, open) {
        if (ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.button !== 0) {
            return;
        }
        ev.preventDefault();
        open();
    }

    openHome() {
        this.actionService.doAction("om_theme_pro.action_home", { clearBreadcrumbs: true });
    }

    openApp(app) {
        if (this.collapsed() && app.id === this.currentApp?.id) {
            this.toggleCollapsed();
            return;
        }
        this.menuService.selectMenu(app);
    }

    openMenu(menu) {
        this.menuService.selectMenu(menu);
    }

    toggleFolded(menu) {
        const folded = new Set(this.folded());
        folded.has(menu.id) ? folded.delete(menu.id) : folded.add(menu.id);
        this.folded.set(folded);
    }

    toggleCollapsed() {
        const collapsed = !this.collapsed();
        this.collapsed.set(collapsed);
        browser.localStorage.setItem(COLLAPSED_KEY, collapsed ? "1" : "0");
    }

    /** Right click on an app of the rail pins it at the top, or unpins it. */
    async togglePin(ev, app) {
        ev.preventDefault();
        const key = this.appKey(app);
        const pinned = this.isPinned(app) ? this.pinned().filter((k) => k !== key) : [...this.pinned(), key];
        this.pinned.set(pinned);
        session.om_pro_pinned_apps = pinned;
        this.notification.add(
            pinned.includes(key) ? _t("%s pinned at the top", app.name) : _t("%s unpinned", app.name),
            { type: "info" }
        );
        await this.orm.write("res.users", [user.userId], { om_pro_pinned_apps: pinned });
    }

    // ------------------------------------------------------------------
    // flyout: the menus of an app beside the rail, while the panel is folded
    // ------------------------------------------------------------------

    onRailEnter(ev, app) {
        if (this.panelVisible) {
            return;
        }
        const top = ev.currentTarget.getBoundingClientRect().top;
        browser.clearTimeout(this.flyoutTimer);
        this.flyoutTimer = browser.setTimeout(() => this.flyout.set({ app, top }), this.flyout() ? 0 : 150);
    }

    onRailLeave() {
        browser.clearTimeout(this.flyoutTimer);
        this.flyoutTimer = browser.setTimeout(() => this.flyout.set(null), 250);
    }

    onFlyoutEnter() {
        browser.clearTimeout(this.flyoutTimer);
    }

    get flyoutStyle() {
        const top = Math.max(8, Math.min(this.flyout()?.top ?? 0, window.innerHeight - 360));
        return `top: ${top}px;`;
    }

    openFromFlyout(menu) {
        this.flyout.set(null);
        this.openMenu(menu);
    }

    // ------------------------------------------------------------------
    // resizing the panel by its edge
    // ------------------------------------------------------------------

    onResizeStart(ev) {
        ev.preventDefault();
        const startX = ev.clientX;
        const startWidth = this.panelWidth();
        document.body.classList.add("o_pro_resizing");
        const move = (moveEv) => {
            const width = Math.round(startWidth + moveEv.clientX - startX);
            this.panelWidth.set(Math.max(PANEL_WIDTH.min, Math.min(PANEL_WIDTH.max, width)));
            document.body.style.setProperty("--pro-panel-width", `${this.panelWidth()}px`);
        };
        const stop = () => {
            window.removeEventListener("pointermove", move);
            window.removeEventListener("pointerup", stop);
            document.body.classList.remove("o_pro_resizing");
            browser.localStorage.setItem(WIDTH_KEY, String(this.panelWidth()));
            // lists measure their columns again on a resize of the window
            window.dispatchEvent(new Event("resize"));
        };
        window.addEventListener("pointermove", move);
        window.addEventListener("pointerup", stop);
    }

    resetWidth() {
        this.panelWidth.set(PANEL_WIDTH.default);
        browser.localStorage.removeItem(WIDTH_KEY);
        document.body.style.setProperty("--pro-panel-width", `${PANEL_WIDTH.default}px`);
    }

    onFilterKeydown(ev) {
        if (ev.key === "Escape") {
            this.filter.set("");
        } else if (ev.key === "Enter") {
            const first = this.firstLeaf(this.sections);
            if (first) {
                this.openMenu(first);
            }
        }
    }

    firstLeaf(menus) {
        for (const menu of menus) {
            if (menu.childrenTree?.length) {
                const leaf = this.firstLeaf(menu.childrenTree);
                if (leaf) {
                    return leaf;
                }
            } else if (menu.actionID) {
                return menu;
            }
        }
        return null;
    }
}
