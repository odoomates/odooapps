import { Component } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { session } from "@web/session";

/**
 * The banner shown while the session is served as another user: subclasses
 * give the template, the key of the switch in the session info and the
 * route that ends it.
 */
export class SessionSwitchBanner extends Component {
    static template = "";
    static sessionKey = "";
    static stopRoute = "";

    get data() {
        return session[this.constructor.sessionKey];
    }

    async stop() {
        const { url } = await rpc(this.constructor.stopRoute);
        browser.location.href = url;
    }
}

// what the web client reopens on load: the screen of the session's other user
const RESTORED_KEYS = ["current_action", "current_state", "menu_id"];

/**
 * Register a session switch in the web client: switching user or coming
 * back starts from a clean page (the web client would otherwise reopen the
 * last screen of the other user), and the banner is shown while switched.
 */
export function registerSessionSwitch({ Banner, service, component, storageKey }) {
    const data = session[Banner.sessionKey];
    registry.category("services").add(service, {
        start() {
            const current = data ? String(data.until) : "";
            try {
                if ((browser.sessionStorage.getItem(storageKey) || "") !== current) {
                    for (const key of RESTORED_KEYS) {
                        browser.sessionStorage.removeItem(key);
                    }
                    if (current) {
                        browser.sessionStorage.setItem(storageKey, current);
                    } else {
                        browser.sessionStorage.removeItem(storageKey);
                    }
                }
            } catch {
                // no session storage: nothing was stored either
            }
        },
    });
    if (data) {
        registry.category("main_components").add(component, { Component: Banner });
    }
}
