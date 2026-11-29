import { browser } from "@web/core/browser/browser";
import { cookie } from "@web/core/browser/cookie";
import { _t } from "@web/core/l10n/translation";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { session } from "@web/session";

/**
 * The colour scheme of the user. The server serves the light or the dark styles; with "Same as my
 * device" it reads the scheme of the device from a cookie, which is set here, and the page reloads
 * once when the device and the page differ (and again when the device switches).
 */
const served = () => (document.querySelector("link[href*='web.assets_web_dark']") ? "dark" : "light");
const deviceScheme = () => (browser.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light");

function followDevice() {
    if (session.om_pro_color_scheme !== "system") {
        return;
    }
    const sync = () => {
        const scheme = deviceScheme();
        if (cookie.get("color_scheme") !== scheme) {
            cookie.set("color_scheme", scheme);
        }
        if (served() !== scheme) {
            browser.location.reload();
        }
    };
    sync();
    browser.matchMedia?.("(prefers-color-scheme: dark)").addEventListener("change", sync);
}
followDevice();

/** Switch between light and dark from the user menu. */
registry.category("user_menuitems").add("om_theme_pro.color_scheme", () => ({
    type: "item",
    id: "om_theme_pro_color_scheme",
    description: served() === "dark" ? _t("Light mode") : _t("Dark mode"),
    callback: async () => {
        const scheme = served() === "dark" ? "light" : "dark";
        await rpc("/web/dataset/call_kw/res.users/write", {
            model: "res.users",
            method: "write",
            args: [[user.userId], { om_pro_color_scheme: scheme }],
            kwargs: {},
        });
        cookie.set("color_scheme", scheme);
        browser.location.reload();
    },
    sequence: 45,
}));
