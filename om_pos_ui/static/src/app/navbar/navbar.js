/** @odoo-module */

import { Navbar } from "@point_of_sale/app/navbar/navbar";
import { Input } from "@point_of_sale/app/generic_components/inputs/input/input";
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { onMounted, onWillUnmount, useState } from "@odoo/owl";
import { currentScreen, isDashUi, isModernUi, isTouchUi } from "@om_pos_ui/app/pos_ui_utils";

// The looks put the product search in the top bar.
Navbar.components = { ...Navbar.components, Input };

const TEXT_INPUTS = "input:not([type=checkbox]):not([type=radio]):not([type=button]), textarea, select, [contenteditable=true]";

/**
 * Touch & Scan top bar: shop and session, network and sync state, clock, cashier
 * and a scan indicator that is live while key strokes go to the barcode reader,
 * i.e. while no text field has the focus.
 */
patch(Navbar.prototype, {
    setup() {
        super.setup(...arguments);
        this.omBar = useState({ now: new Date(), scanReady: true });
        if (!isTouchUi(this.pos.config)) {
            return;
        }
        const refreshFocus = () => {
            const active = document.activeElement;
            this.omBar.scanReady = !(active && active.matches?.(TEXT_INPUTS));
        };
        let timer = null;
        const onFocusOut = () => setTimeout(refreshFocus);
        // Ctrl + K (Cmd + K) puts the cursor in the product search.
        const onKeyDown = (ev) => {
            if ((ev.ctrlKey || ev.metaKey) && !ev.altKey && ev.key?.toLowerCase() === "k") {
                const input = document.querySelector(".pos-topheader .om-search input");
                if (input) {
                    ev.preventDefault();
                    input.focus();
                    input.select?.();
                }
            }
        };
        onMounted(() => {
            timer = setInterval(() => {
                this.omBar.now = new Date();
            }, 15000);
            document.addEventListener("focusin", refreshFocus);
            document.addEventListener("focusout", onFocusOut);
            document.addEventListener("keydown", onKeyDown);
            refreshFocus();
        });
        onWillUnmount(() => {
            clearInterval(timer);
            document.removeEventListener("focusin", refreshFocus);
            document.removeEventListener("focusout", onFocusOut);
            document.removeEventListener("keydown", onKeyDown);
        });
    },
    get omModern() {
        return isModernUi(this.pos.config);
    },
    /** The looks: product search in the top bar, on the product screen. */
    get omShowSearch() {
        return this.omModern && currentScreen(this.pos) === "ProductScreen" && !this.pos.tempScreen;
    },
    get omTouch() {
        return isTouchUi(this.pos.config);
    },
    get omDash() {
        return isDashUi(this.pos.config);
    },
    get omSearchPlaceholder() {
        if (this.omDash) {
            return this.ui.isSmall ? _t("Search products...") : _t("Search products... (Ctrl + K)");
        }
        return this.omTouch ? _t("Scan or search products") : _t("Search products...");
    },
    get omDate() {
        try {
            return this.omBar.now.toLocaleDateString([], { month: "short", day: "numeric", year: "numeric" });
        } catch {
            return "";
        }
    },
    get omLogoUrl() {
        const company = this.pos.company;
        return this.pos.config.om_ui_company_logo && company
            ? `/web/image/res.company/${company.id}/logo/150x60`
            : false;
    },
    get omMonogram() {
        return (this.pos.config.name || "").trim().charAt(0).toUpperCase() || "P";
    },
    get omClock() {
        try {
            return this.omBar.now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
        } catch {
            return "";
        }
    },
    get omCashierName() {
        return this.pos.get_cashier()?.name || "";
    },
    get omSessionName() {
        return this.pos.pos_session?.name || "";
    },
    get omNetwork() {
        const synch = this.pos.synch || {};
        const pending = synch.pending || 0;
        if (["disconnected", "error"].includes(synch.status)) {
            return { state: "offline", label: _t("Offline"), pending };
        }
        if (synch.status === "connecting") {
            return { state: "syncing", label: _t("Syncing"), pending };
        }
        if (pending) {
            return { state: "pending", label: _t("To sync"), pending };
        }
        return { state: "online", label: _t("Online"), pending: 0 };
    },
    /** As the sync button of the point of sale: send the orders waiting. */
    omSync() {
        if (this.pos.synch?.status !== "connected") {
            this.pos.showOfflineWarning = true;
        }
        this.pos.push_orders({ show_error: true });
    },
    get omScanLive() {
        return (
            this.omBar.scanReady &&
            !this.pos.tempScreen &&
            currentScreen(this.pos) === "ProductScreen"
        );
    },
    get omScanTitle() {
        return this.omScanLive ? _t("Ready to scan") : _t("Tap to scan");
    },
    omArmScanner() {
        const active = document.activeElement;
        if (active && active.matches?.(TEXT_INPUTS)) {
            active.blur();
        }
        this.omBar.scanReady = true;
    },
});
