import { Navbar } from "@point_of_sale/app/components/navbar/navbar";
import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { onMounted, onWillUnmount, proxy } from "@odoo/owl";
import { isDashUi, isTouchUi } from "@om_pos_ui/app/pos_ui_utils";

const TEXT_INPUTS = "input:not([type=checkbox]):not([type=radio]):not([type=button]), textarea, select, [contenteditable=true]";

/**
 * Touch & Scan top bar: shop and session, network and sync state, clock, cashier
 * and a scan indicator that is live while key strokes go to the barcode reader,
 * i.e. while no text field has the focus.
 */
patch(Navbar.prototype, {
    setup() {
        super.setup(...arguments);
        this.omBar = proxy({ now: new Date(), scanReady: true });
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
                const input = document.querySelector(".pos-topheader .pos-rightheader input");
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
        return this.pos.accessRight?.cashier?.name || "";
    },
    get omSessionName() {
        return this.pos.session?.name || "";
    },
    get omNetwork() {
        const network = this.pos.data.network;
        const pending = network.unsyncData?.length || 0;
        if (network.offline) {
            return { state: "offline", label: _t("Offline"), pending };
        }
        if (network.loading) {
            return { state: "syncing", label: _t("Syncing"), pending };
        }
        if (pending) {
            return { state: "pending", label: _t("To sync"), pending };
        }
        return { state: "online", label: _t("Online"), pending: 0 };
    },
    get omScanLive() {
        return (
            this.omBar.scanReady &&
            !this.pos.scanning &&
            this.pos.router.currentScreen() === "ProductScreen"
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
