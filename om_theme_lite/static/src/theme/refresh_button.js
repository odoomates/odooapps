/** @odoo-module **/

import { Component, onMounted, onWillUnmount, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { usePopover } from "@web/core/popover/popover_hook";
import { patch } from "@web/core/utils/patch";
import { sprintf } from "@web/core/utils/strings";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { viewModelOf } from "./list_tools";

const AUTO_PREFIX = "om_theme_lite.auto_refresh:";
// sent by Model._om_reload_views() on the server
const RELOAD_VIEWS = "om_theme_lite/reload_views";
export const AUTO_REFRESH_INTERVALS = [10, 30, 60, 300, 900];

/** The small menu of auto refresh intervals, opened under the refresh button. */
export class AutoRefreshMenu extends Component {
    select(seconds) {
        this.props.onSelect(seconds);
        this.props.close();
    }
}
AutoRefreshMenu.template = "om_theme_lite.AutoRefreshMenu";
AutoRefreshMenu.props = {
    options: Array,
    current: Number,
    onSelect: Function,
    close: Function,
};

/**
 * A refresh button beside the pager.
 *
 * It reloads what the view shows - the records of a list or a kanban, the figures
 * of a pivot or a graph - with the same filters, without reloading the page. Views
 * without a search, such as a single record, have nothing to refresh this way and
 * get no button.
 *
 * On lists and kanbans a double click on it opens a small menu to have the view
 * reload itself every few seconds or minutes, remembered in the browser per model.
 * Those views also reload when the server asks for it (an automated action calling
 * _om_reload_views()). Either way a reload waits while the browser tab is hidden, a
 * line is being edited, records are selected or a dialog is open, so it never takes
 * work away from the user.
 */
patch(ControlPanel.prototype, "om_theme_lite.refresh", {
    setup() {
        this._super(...arguments);
        this.omPopover = usePopover();
        this.omAutoState = useState({ seconds: 0 });
        if (!this.omCanAutoRefresh()) {
            return;
        }
        this.omAutoState.seconds =
            parseInt(browser.localStorage.getItem(this.omAutoKey()) || "0", 10) || 0;
        // read from the services directly: useService() cannot wrap this one
        const bus = this.env.services.bus_service;
        const onNotification = ({ detail: notifications }) => {
            for (const { type, payload } of notifications || []) {
                if (type === RELOAD_VIEWS && payload?.model === this.env.searchModel?.resModel) {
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
        onMounted(() => {
            bus?.addEventListener("notification", onNotification);
            document.addEventListener("visibilitychange", this.omOnVisible);
            this.omStartTimer();
        });
        onWillUnmount(() => {
            bus?.removeEventListener("notification", onNotification);
            document.removeEventListener("visibilitychange", this.omOnVisible);
            this.omStopTimer();
            this.omCloseAutoMenu();
        });
    },

    omCanRefresh() {
        return Boolean(this.env.searchModel) && this.env.config?.viewType !== "form";
    },

    omCanAutoRefresh() {
        return (
            Boolean(this.env.searchModel?.resModel) &&
            ["list", "kanban"].includes(this.env.config?.viewType)
        );
    },

    omAutoKey() {
        return `${AUTO_PREFIX}${this.env.searchModel.resModel}`;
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
                current?.label || seconds
            );
        }
        return _t("Refresh (double-click for auto refresh)");
    },

    omRefresh() {
        this.env.searchModel.search();
    },

    omOpenAutoMenu(ev) {
        if (!this.omCanAutoRefresh()) {
            return;
        }
        this.omCloseAutoMenu();
        this.omCloseMenu = this.omPopover.add(
            ev.currentTarget,
            AutoRefreshMenu,
            {
                options: this.omAutoIntervals(),
                current: this.omAutoState.seconds,
                onSelect: (seconds) => this.omSetAutoRefresh(seconds),
            },
            {
                position: "bottom-end",
                popoverClass: "o_om_auto_refresh_popover",
                onClose: () => {
                    this.omCloseMenu = null;
                },
            }
        );
    },

    omCloseAutoMenu() {
        if (this.omCloseMenu) {
            this.omCloseMenu();
            this.omCloseMenu = null;
        }
    },

    omSetAutoRefresh(seconds) {
        this.omAutoState.seconds = seconds;
        if (seconds) {
            browser.localStorage.setItem(this.omAutoKey(), String(seconds));
        } else {
            browser.localStorage.removeItem(this.omAutoKey());
        }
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

    /** Whether reloading now could take something away from the user. */
    omIsBusy() {
        const root = viewModelOf(this.env)?.root;
        return Boolean(
            root?.editedRecord ||
                root?.selection?.length ||
                root?.isDomainSelected ||
                document.querySelector(".modal, .o_kanban_quick_create")
        );
    },

    /** The reload of auto refresh and of server requests: skipped while busy. */
    async omSoftRefresh() {
        if (document.hidden) {
            this.omMissedRefresh = true;
            return;
        }
        if (this.omIsBusy()) {
            return;
        }
        this.omMissedRefresh = false;
        // the model reloads with what is on screen now: the page, the open groups
        const model = viewModelOf(this.env);
        if (model?.load && model.root) {
            await model.load({ offset: model.root.offset });
        } else {
            this.env.searchModel.search();
        }
    },
});
