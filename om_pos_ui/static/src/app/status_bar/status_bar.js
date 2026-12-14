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
        const network = this.pos.data.network;
        if (network.offline) {
            return { state: "offline", label: _t("Offline") };
        }
        if (network.loading || network.unsyncData?.length) {
            return { state: "syncing", label: _t("Syncing") };
        }
        return { state: "online", label: _t("Online") };
    }

    get sessionOrders() {
        const sessionId = this.pos.session?.id;
        return this.pos.models["pos.order"].filter(
            (order) =>
                order.finalized &&
                order.state !== "cancel" &&
                (!sessionId || order.session_id?.id === sessionId)
        );
    }

    get salesText() {
        const total = this.sessionOrders.reduce((sum, order) => sum + (order.get_total_with_tax() || 0), 0);
        return formatCurrency(total, this.pos.currency.id);
    }

    get ordersCount() {
        return this.sessionOrders.length;
    }

    get canSwitchUser() {
        return Boolean(this.pos.config.module_pos_hr);
    }

    switchUser() {
        // The login screen of the employees lists the cashiers to switch to.
        return this.pos.showLoginScreen();
    }

    lock() {
        return this.pos.showLoginScreen();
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
            !["LoginScreen", "SaverScreen"].includes(screen)
        );
    },
});
