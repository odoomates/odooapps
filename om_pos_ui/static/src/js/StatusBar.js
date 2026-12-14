/** @odoo-module */

import PosComponent from "point_of_sale.PosComponent";
import Registries from "point_of_sale.Registries";
import core from "web.core";

const _t = core._t;
const { onMounted, onWillUnmount, useState } = owl.hooks;

/**
 * Retail Dashboard status bar: connection, sales and orders of the session known
 * on this device, and the cashier actions of the point of sale.
 */
class OmStatusBar extends PosComponent {
    setup() {
        super.setup();
        this.state = useState({
            fullscreen: Boolean(document.fullscreenElement),
            synch: { ...(this.env.pos.get("synch") || {}) },
        });
        const onChange = () => {
            this.state.fullscreen = Boolean(document.fullscreenElement);
        };
        onMounted(() => {
            document.addEventListener("fullscreenchange", onChange);
            this.env.pos.on("change:synch", (pos, synch) => (this.state.synch = { ...synch }), this);
        });
        onWillUnmount(() => {
            document.removeEventListener("fullscreenchange", onChange);
            this.env.pos.off("change:synch", null, this);
        });
    }

    get network() {
        const synch = this.state.synch || {};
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
        return this.env.pos.omGetSessionStats();
    }

    get salesText() {
        return this.env.pos.format_currency(this.stats.total);
    }

    get ordersCount() {
        return this.stats.count;
    }

    /** The login screen of the employees, to switch cashier or lock the point of sale. */
    get canLock() {
        return Boolean(this.env.pos.config.module_pos_hr);
    }

    async lock() {
        await this.showTempScreen("LoginScreen");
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
OmStatusBar.template = "om_pos_ui.StatusBar";
Registries.Component.add(OmStatusBar);

export default OmStatusBar;
