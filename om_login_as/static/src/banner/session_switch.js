/** @odoo-module **/

import { browser } from "@web/core/browser/browser";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { session } from "@web/session";

/**
 * The banner shown while the session is served as another user: subclasses
 * give the template, the key of the switch in the session info and the
 * route that ends it.
 */
export class SessionSwitchBanner extends owl.Component {
    setup() {
        this.rpc = useService("rpc");
    }

    get data() {
        return session[this.constructor.sessionKey];
    }

    async stop() {
        const { url, cids } = await this.rpc(this.constructor.stopRoute);
        if (cids) {
            // the web client moved the company cookie to the user's companies
            document.cookie = `cids=${cids}; path=/`;
        }
        const target = new URL(url, browser.location.href);
        const here = new URL(browser.location.href);
        browser.location.href = url;
        if (target.pathname === here.pathname && target.search === here.search) {
            // Odoo 15 URLs differ by their hash only: load the page again
            browser.location.reload();
        }
    }
}

SessionSwitchBanner.sessionKey = "";
SessionSwitchBanner.stopRoute = "";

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
