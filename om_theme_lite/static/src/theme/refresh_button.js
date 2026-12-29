/** @odoo-module **/

import { browser } from "@web/core/browser/browser";
import { localization } from "@web/core/l10n/localization";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { sprintf } from "@web/core/utils/strings";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import LegacyControlPanel from "web.ControlPanel";

const { useState, useExternalListener } = owl.hooks;

const AUTO_PREFIX = "om_theme_lite.auto_refresh:";
// sent by Model._om_reload_views() on the server
const RELOAD_VIEWS = "om_theme_lite/reload_views";
export const AUTO_REFRESH_INTERVALS = [10, 30, 60, 300, 900];

/**
 * A refresh button beside the pager.
 *
 * It reloads what the view shows - the records of a list or a kanban, the figures
 * of a pivot or a graph - with the same filters, without reloading the page. Views
 * without a search, such as a single record, have nothing to refresh this way and
 * get no button.
 */
patch(ControlPanel.prototype, "om_theme_lite.refresh", {
    omCanRefresh() {
        return Boolean(this.env.searchModel) && this.env.config.viewType !== "form";
    },

    omRefresh() {
        this.env.searchModel.search();
    },
});

/**
 * The same for the older views: list, kanban, form and the rest.
 *
 * On lists and kanbans a double click on it opens a small menu to have the view
 * reload itself every few seconds or minutes, remembered in the browser per model.
 * Those views also reload when the server asks for it (an automated action calling
 * _om_reload_views()). Either way a reload waits while the browser tab is hidden, a
 * line is being edited, records are selected or a dialog is open, so it never takes
 * work away from the user.
 */
patch(LegacyControlPanel.prototype, "om_theme_lite.refresh", {
    setup() {
        this._super(...arguments);
        this.omAutoState = useState({ seconds: 0, menuStyle: null });
        if (!this.omCanAutoRefresh()) {
            return;
        }
        this.omAutoState.seconds =
            parseInt(browser.localStorage.getItem(this.omAutoKey()) || "0", 10) || 0;
        this.omOnNotification = (notifications) => {
            for (const { type, payload } of notifications || []) {
                if (type === RELOAD_VIEWS && payload && payload.model === this.omModelName()) {
                    this.omSoftRefresh();
                    return;
                }
            }
        };
        this.omOnVisible = () => {
            if (!document.hidden && this.omMissedRefresh) {
                this.omSoftRefresh();
            }
        };
        // the auto refresh menu closes on a click elsewhere or on Escape
        useExternalListener(
            window,
            "click",
            (ev) => {
                if (this.omAutoState.menuStyle && !ev.target.closest(".o_om_auto_refresh_menu")) {
                    this.omCloseAutoMenu();
                }
            },
            true
        );
        useExternalListener(window, "keydown", (ev) => {
            if (ev.key === "Escape" && this.omAutoState.menuStyle) {
                this.omCloseAutoMenu();
            }
        });
    },

    mounted() {
        this._super(...arguments);
        if (!this.omCanAutoRefresh()) {
            return;
        }
        const bus = this.env.services && this.env.services.bus_service;
        if (bus) {
            bus.onNotification(this, this.omOnNotification);
        }
        document.addEventListener("visibilitychange", this.omOnVisible);
        this.omStartTimer();
    },

    willUnmount() {
        if (this.omCanAutoRefresh()) {
            const bus = this.env.services && this.env.services.bus_service;
            if (bus) {
                bus.off("notification", this);
            }
            document.removeEventListener("visibilitychange", this.omOnVisible);
            this.omStopTimer();
            this.omCloseAutoMenu();
        }
        this._super(...arguments);
    },

    omCanRefresh() {
        return Boolean(this.model) && Boolean(this.props.view) && this.props.view.type !== "form";
    },

    omRefresh() {
        this.model.trigger("search", this.model.get("query"));
    },

    omModelName() {
        const searchModel = this.props.searchModel;
        return searchModel && searchModel.config && searchModel.config.modelName;
    },

    omCanAutoRefresh() {
        return (
            Boolean(this.props.searchModel && this.omModelName()) &&
            Boolean(this.props.view) &&
            ["list", "kanban"].includes(this.props.view.type)
        );
    },

    omAutoKey() {
        return `${AUTO_PREFIX}${this.omModelName()}`;
    },

    omAutoIntervals() {
        return [
            { seconds: 0, label: _t("Off") },
            ...AUTO_REFRESH_INTERVALS.map((seconds) => ({
                seconds,
                label:
                    seconds < 60
                        ? sprintf(_t("Every %s seconds"), seconds)
                        : seconds === 60
                        ? _t("Every minute")
                        : sprintf(_t("Every %s minutes"), seconds / 60),
            })),
        ];
    },

    omRefreshTitle() {
        if (!this.omCanAutoRefresh()) {
            return _t("Refresh");
        }
        const seconds = this.omAutoState.seconds;
        if (seconds) {
            const current = this.omAutoIntervals().find((option) => option.seconds === seconds);
            return sprintf(
                _t("Refresh - auto refresh: %s (double-click to change)"),
                (current && current.label) || seconds
            );
        }
        return _t("Refresh (double-click for auto refresh)");
    },

    omOpenAutoMenu(ev) {
        if (!this.omCanAutoRefresh()) {
            return;
        }
        // under the button, its end edge on the button's end edge
        const rect = ev.currentTarget.getBoundingClientRect();
        const side =
            localization.direction === "rtl"
                ? `left: ${Math.round(rect.left)}px; right: auto;`
                : `right: ${Math.round(document.documentElement.clientWidth - rect.right)}px; left: auto;`;
        this.omAutoState.menuStyle = `top: ${Math.round(rect.bottom + 2)}px; ${side}`;
    },

    omCloseAutoMenu() {
        if (this.omAutoState.menuStyle) {
            this.omAutoState.menuStyle = null;
        }
    },

    omSetAutoRefresh(seconds) {
        this.omAutoState.seconds = seconds;
        if (seconds) {
            browser.localStorage.setItem(this.omAutoKey(), String(seconds));
        } else {
            browser.localStorage.removeItem(this.omAutoKey());
        }
        this.omCloseAutoMenu();
        this.omStartTimer();
    },

    omStartTimer() {
        this.omStopTimer();
        const seconds = this.omAutoState.seconds;
        if (seconds) {
            this.omTimer = browser.setInterval(() => this.omSoftRefresh(), seconds * 1000);
        }
    },

    omStopTimer() {
        if (this.omTimer) {
            browser.clearInterval(this.omTimer);
            this.omTimer = null;
        }
    },

    /**
     * The reload of auto refresh and of server requests. The view's controller does
     * it (list_tools.js) and skips it while lines are edited or selected.
     */
    omSoftRefresh() {
        if (document.hidden) {
            this.omMissedRefresh = true;
            return;
        }
        if (document.querySelector(".modal, .o_kanban_quick_create")) {
            return;
        }
        this.omMissedRefresh = false;
        this.trigger("om-soft-refresh");
    },
});
