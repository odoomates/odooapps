/** @odoo-module */

import { Component, onMounted, onWillUnmount, useState } from "@odoo/owl";
import { Chrome } from "@point_of_sale/app/pos_app";
import { usePos } from "@point_of_sale/app/store/pos_hook";
import { useService } from "@web/core/utils/hooks";
import { formatCurrency } from "@web/core/currency";
import { _t } from "@web/core/l10n/translation";
import { currentScreen, uiStyle } from "@om_pos_ui/app/pos_ui_utils";

/**
 * Retail Dashboard status bar: connection, sales and orders of the session known
 * on this device, and the cashier actions of the point of sale.
 */
export class OmStatusBar extends Component {
    static template = "om_pos_ui.StatusBar";

    setup() {
        this.pos = usePos();
        this.ui = useService("ui");
        this.state = useState({ fullscreen: Boolean(document.fullscreenElement) });
        const onChange = () => {
            this.state.fullscreen = Boolean(document.fullscreenElement);
        };
        onMounted(() => document.addEventListener("fullscreenchange", onChange));
        onWillUnmount(() => document.removeEventListener("fullscreenchange", onChange));
    }

    get network() {
        const synch = this.pos.synch || {};
        if (["disconnected", "error"].includes(synch.status)) {
            return { state: "offline", label: _t("Offline") };
        }
        if (synch.status === "connecting" || synch.pending) {
            return { state: "syncing", label: _t("Syncing") };
        }
        return { state: "online", label: _t("Online") };
    }

    /** Sales and orders validated on this device in the session. */
    get stats() {
        return this.pos.omGetSessionStats();
    }

    get salesText() {
        return formatCurrency(this.stats.total, this.pos.currency.id);
    }

    get ordersCount() {
        return this.stats.count;
    }

    /** The login screen of the employees, to switch cashier or lock the point of sale. */
    get canLock() {
        return Boolean(this.pos.config.module_pos_hr) && Boolean(this.pos.reset_cashier);
    }

    async lock() {
        this.pos.reset_cashier();
        await this.pos.showTempScreen("LoginScreen");
    }

    get fullscreenTitle() {
        return this.state.fullscreen ? _t("Exit full screen") : _t("Full screen");
    }

    toggleFullscreen() {
        try {
            if (document.fullscreenElement) {
                document.exitFullscreen();
            } else {
                document.documentElement.requestFullscreen();
            }
        } catch {
            // Full screen not allowed by the browser.
        }
    }
}

Chrome.components = { ...Chrome.components, OmStatusBar };

Object.defineProperty(Chrome.prototype, "omStatusBar", {
    configurable: true,
    get() {
        const screen = currentScreen(this.pos);
        return (
            uiStyle(this.pos.config) === "dashboard" &&
            this.pos.tempScreen?.name !== "LoginScreen" &&
            screen !== "LoginScreen"
        );
    },
});
