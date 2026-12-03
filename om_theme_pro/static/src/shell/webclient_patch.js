import { browser } from "@web/core/browser/browser";
import { patch } from "@web/core/utils/patch";
import { WebClient } from "@web/webclient/webclient";

import { ProSidebar } from "../sidebar/sidebar";

export const HOME_TAG = "om_theme_pro.home";

/** Leave no app open, in the menu service and in the tab's storage. */
export function clearCurrentApp(menuService) {
    menuService.setCurrentMenu({ appID: null });
    try {
        browser.sessionStorage.removeItem("menu_id");
    } catch {
        // the storage is a convenience: losing it must not break the home page
    }
}

WebClient.components = { ...WebClient.components, ProSidebar };

patch(WebClient.prototype, {
    /** The home page of the theme opens instead of the first app. */
    _loadDefaultApp() {
        return this.actionService.doAction("om_theme_pro.action_home", { clearBreadcrumbs: true });
    },

    /**
     * The web client brings back the app last opened in the tab once the route is loaded, which
     * would show the menus of that app beside the home page: they are cleared after it.
     */
    async loadRouterState() {
        await super.loadRouterState(...arguments);
        if (this.actionService.currentController?.action?.tag === HOME_TAG) {
            clearCurrentApp(this.menuService);
        }
    },
});
