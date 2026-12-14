/** @odoo-module */

import Chrome from "point_of_sale.Chrome";
import PosComponent from "point_of_sale.PosComponent";
import Registries from "point_of_sale.Registries";
import core from "web.core";
import {
    currentScreen,
    isDashUi,
    isModernUi,
    isTouchUi,
    omChrome,
    uiStyle,
} from "@om_pos_ui/js/pos_ui_utils";
import { applyCustomColors } from "@om_pos_ui/js/custom_colors";

const _t = core._t;
const { onMounted, onWillUnmount, useState } = owl.hooks;

const TEXT_INPUTS =
    "input:not([type=checkbox]):not([type=radio]):not([type=button]), textarea, select, [contenteditable=true]";

/**
 * The look is set by classes on <body>, so the popups follow the same theme. The
 * custom colours of the config are CSS variables on <body> for the same reason.
 *
 * Touch & Scan top bar: shop and session, product search, network and sync
 * state, clock and a scan indicator that is live while key strokes go to the
 * barcode reader, i.e. while no text field has the focus.
 */
const OmChrome = (Chrome) =>
    class extends Chrome {
        setup() {
            super.setup();
            omChrome.current = this;
            this.omBar = useState({ now: new Date(), scanReady: true, looks: false });
            const refreshFocus = () => {
                const active = document.activeElement;
                this.omBar.scanReady = !(active && active.matches?.(TEXT_INPUTS));
            };
            const onFocusOut = () => setTimeout(refreshFocus);
            // Ctrl + K (Cmd + K) puts the cursor in the product search.
            const onKeyDown = (ev) => {
                if (!this.omBar.looks) {
                    return;
                }
                if ((ev.ctrlKey || ev.metaKey) && !ev.altKey && ev.key?.toLowerCase() === "k") {
                    const input = document.querySelector(".pos-topheader .om-search input");
                    if (input) {
                        ev.preventDefault();
                        input.focus();
                        input.select?.();
                    }
                }
            };
            let timer = null;
            onMounted(() => {
                timer = setInterval(() => {
                    this.omBar.now = new Date();
                }, 15000);
                document.addEventListener("focusin", refreshFocus);
                document.addEventListener("focusout", onFocusOut);
                document.addEventListener("keydown", onKeyDown);
            });
            onWillUnmount(() => {
                if (omChrome.current === this) {
                    omChrome.current = null;
                }
                this.omRemoveLook?.();
                clearInterval(timer);
                document.removeEventListener("focusin", refreshFocus);
                document.removeEventListener("focusout", onFocusOut);
                document.removeEventListener("keydown", onKeyDown);
            });
        }
        /** The config is loaded with the data, after setup: the look is applied then. */
        _buildChrome() {
            super._buildChrome(...arguments);
            this.omApplyLook();
        }
        omApplyLook() {
            const config = this.env.pos?.config;
            if (!isModernUi(config) || this.omRemoveLook) {
                return;
            }
            const body = document.body;
            const style = uiStyle(config);
            const dash = isDashUi(config);
            let categories = config.om_ui_category_position || "side";
            if (dash) {
                categories = ["bigtouch", "restaurant"].includes(style) ? "top" : "side";
            }
            const classes = [
                "om-pos-ui",
                `om-density-${config.om_ui_density || "comfortable"}`,
                `om-cat-${categories}`,
            ];
            if (isTouchUi(config)) {
                classes.push("om-touch");
            }
            if (dash) {
                classes.push("om-dash", `om-dash-${style}`);
            }
            body.classList.add(...classes);
            const mode = style === "elegant" ? "dark" : config.om_ui_color_mode || "light";
            let media = null;
            let customVars = [];
            const applyDark = () => {
                const dark = mode === "dark" || (mode === "auto" && media?.matches);
                body.classList.toggle("om-dark", Boolean(dark));
                if (config.om_ui_custom_colors || customVars.length) {
                    customVars = applyCustomColors(body, config, Boolean(dark), customVars);
                }
            };
            if (mode === "auto" && window.matchMedia) {
                media = window.matchMedia("(prefers-color-scheme: dark)");
                media.addEventListener("change", applyDark);
            }
            applyDark();
            this.omBar.looks = true;
            this.omRemoveLook = () => {
                media?.removeEventListener("change", applyDark);
                body.classList.remove(...classes, "om-dark");
                if (customVars.length) {
                    customVars = applyCustomColors(body, {}, false, customVars);
                }
            };
        }
        get omModern() {
            return this.omBar.looks && isModernUi(this.env.pos.config);
        }
        get omTouch() {
            return this.omModern && isTouchUi(this.env.pos.config);
        }
        get omDash() {
            return this.omModern && isDashUi(this.env.pos.config);
        }
        /** The looks: product search in the top bar, on the product screen. */
        get omShowSearch() {
            return this.omModern && currentScreen() === "ProductScreen" && !this.tempScreen.isShown;
        }
        get omSearchPlaceholder() {
            if (this.omDash) {
                return this.env.isMobile ? _t("Search products...") : _t("Search products... (Ctrl + K)");
            }
            return this.omTouch ? _t("Scan or search products") : _t("Search products...");
        }
        get omDate() {
            try {
                return this.omBar.now.toLocaleDateString([], { month: "short", day: "numeric", year: "numeric" });
            } catch {
                return "";
            }
        }
        get omClock() {
            try {
                return this.omBar.now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
            } catch {
                return "";
            }
        }
        get omLogoUrl() {
            const company = this.env.pos.company;
            return this.env.pos.config.om_ui_company_logo && company
                ? `/web/image/res.company/${company.id}/logo/150x60`
                : false;
        }
        get omMonogram() {
            return (this.env.pos.config.name || "").trim().charAt(0).toUpperCase() || "P";
        }
        get omSessionName() {
            return this.env.pos.pos_session?.name || "";
        }
        get omScanLive() {
            return this.omBar.scanReady && !this.tempScreen.isShown && currentScreen() === "ProductScreen";
        }
        get omScanTitle() {
            return this.omScanLive ? _t("Ready to scan") : _t("Tap to scan");
        }
        omArmScanner() {
            const active = document.activeElement;
            if (active && active.matches?.(TEXT_INPUTS)) {
                active.blur();
            }
            this.omBar.scanReady = true;
        }
        /** Retail Dashboard: status bar under the screens. */
        get omStatusBar() {
            return (
                this.omModern &&
                uiStyle(this.env.pos.config) === "dashboard" &&
                this.state.uiState === "READY" &&
                !(this.tempScreen.isShown && this.tempScreen.name === "LoginScreen") &&
                currentScreen() !== "LoginScreen"
            );
        }
    };

Registries.Component.extend(Chrome, OmChrome);

/**
 * Touch & Scan: network and sync state of the top bar. Tap: send the orders
 * waiting, as the sync button of the point of sale.
 */
class OmNetworkStatus extends PosComponent {
    setup() {
        super.setup();
        const synch = this.env.pos.get("synch") || {};
        this.state = useState({ status: synch.status, pending: synch.pending || 0 });
        onMounted(() => {
            this.env.pos.on(
                "change:synch",
                (pos, value) => {
                    this.state.status = value.status;
                    this.state.pending = value.pending || 0;
                },
                this
            );
        });
        onWillUnmount(() => this.env.pos.off("change:synch", null, this));
    }
    get network() {
        const { status, pending } = this.state;
        if (["disconnected", "error"].includes(status)) {
            return { state: "offline", label: _t("Offline"), pending };
        }
        if (status === "connecting") {
            return { state: "syncing", label: _t("Syncing"), pending };
        }
        if (pending) {
            return { state: "pending", label: _t("To sync"), pending };
        }
        return { state: "online", label: _t("Online"), pending: 0 };
    }
    get icon() {
        const state = this.network.state;
        return state === "offline" ? "offline" : state === "online" ? "online" : "sync";
    }
    onClick() {
        this.env.pos.push_orders(null, { show_error: true });
    }
}
OmNetworkStatus.template = "om_pos_ui.NetworkStatus";
Registries.Component.add(OmNetworkStatus);

export { OmChrome, OmNetworkStatus };
