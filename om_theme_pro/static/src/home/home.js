import { Component, onMounted, signal, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { normalize } from "@web/core/l10n/utils/normalize";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

import { clearCurrentApp } from "../shell/webclient_patch";

/**
 * The home page of Theme Pro: a greeting and every app, with a search to find one by its name.
 */
export class ProHome extends Component {
    static template = "om_theme_pro.Home";

    query = signal("", { type: t.string() });
    props = useProps({ ...standardActionServiceProps });

    setup() {
        this.menuService = useService("menu");
        this.searchRef = signal.ref();
        onMounted(() => {
            clearCurrentApp(this.menuService);
            this.searchRef()?.focus();
        });
    }

    get greeting() {
        const hour = new Date().getHours();
        const name = (user.name || "").split(" ")[0];
        if (hour < 12) {
            return _t("Good morning, %s", name);
        }
        if (hour < 18) {
            return _t("Good afternoon, %s", name);
        }
        return _t("Good evening, %s", name);
    }

    get today() {
        return new Date().toLocaleDateString(user.lang?.replace("_", "-") || undefined, {
            weekday: "long",
            day: "numeric",
            month: "long",
            year: "numeric",
        });
    }

    get apps() {
        const needle = normalize(this.query().trim());
        const apps = this.menuService.getApps();
        return needle ? apps.filter((app) => normalize(app.name).includes(needle)) : apps;
    }

    href(app) {
        return `/odoo/${app.actionPath || "action-" + app.actionID}`;
    }

    openApp(ev, app) {
        if (ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.button !== 0) {
            return;
        }
        ev.preventDefault();
        this.menuService.selectMenu(app);
    }

    onSearchKeydown(ev) {
        if (ev.key === "Escape") {
            this.query.set("");
        } else if (ev.key === "Enter" && this.apps.length) {
            this.menuService.selectMenu(this.apps[0]);
        }
    }
}

registry.category("actions").add("om_theme_pro.home", ProHome);
