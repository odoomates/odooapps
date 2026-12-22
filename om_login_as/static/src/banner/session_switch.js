/** @odoo-module **/

import { Component } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { rpcService } from "@web/core/network/rpc_service";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { patch } from "@web/core/utils/patch";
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

    setup() {
        this.rpc = useService("rpc");
    }

    get data() {
        return session[this.constructor.sessionKey];
    }

    async stop() {
        const { url } = await this.rpc(this.constructor.stopRoute);
        const target = new URL(url, browser.location.href);
        const here = new URL(browser.location.href);
        browser.location.href = url;
        if (target.pathname === here.pathname && target.search === here.search) {
            // Odoo 16 URLs differ by their hash only: load the page again
            browser.location.reload();
        }
    }
}

// each request says which switch its page was loaded in: a page still open
// when the session switches is served as its own user, not as the user of the
// page that replaces it
const PAGE_HEADER = "X-Om-Session-Switch";
const page = () => session.om_session_switch || "0";

patch(rpcService, "om_login_as", {
    start(env) {
        const rpc = this._super(env);
        return (route, params = {}, settings = {}) =>
            rpc(route, params, { ...settings, headers: { ...settings.headers, [PAGE_HEADER]: page() } });
    },
});

// the legacy widgets send theirs through jQuery
const jQuery = window.$;
if (jQuery) {
    jQuery.ajaxPrefilter((options, originalOptions, xhr) => {
        if (!options.crossDomain) {
            xhr.setRequestHeader(PAGE_HEADER, page());
        }
    });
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
