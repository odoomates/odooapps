/** @odoo-module **/

import { Component, onMounted, onWillStart, onWillUnmount, useEffect, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { listView } from "@web/views/list/list_view";
import { ListController } from "@web/views/list/list_controller";
import { renderReceiptDocuments } from "./receipt_loader";

const MODEL = "om.pos.receipt.layout";
const CATEGORIES = ["Retail", "Restaurant", "Cafe", "Fashion", "Grocery", "Tax invoice", "Bilingual", "58mm", "80mm"];

/**
 * Gallery of receipt designs: each card is the receipt itself, rendered by the receipt component of
 * the point of sale for a sample order and scaled down. Previews are loaded when a card scrolls
 * into view. Choosing a card creates a copy of the design (or a blank layout) and opens it.
 */
export class OmReceiptGallery extends Component {
    setup() {
        this.rootRef = useRef("root");
        this.orm = useService("orm");
        this.actionService = useService("action");
        const action = this.props.action || {};
        this.configId = (action.params && action.params.config_id) || (action.context && action.context.config_id) || false;
        this.categories = CATEGORIES;
        this.state = useState({
            designs: [],
            previews: {},
            category: "all",
            country: "",
            bwOnly: false,
            search: "",
            tab: "designs",
            busy: false,
        });
        this.requested = new Set();
        this.queue = [];
        onWillStart(async () => {
            this.state.designs = await this.orm.call(MODEL, "om_gallery_designs", []);
        });
        onMounted(() => {
            // a wide dialog: the action service opens client actions in a large one
            const dialog = this.rootRef.el && this.rootRef.el.closest(".modal-dialog");
            if (dialog) {
                dialog.classList.remove("modal-lg");
                dialog.classList.add("modal-xl");
                // a design is picked by its card: no Ok button
                const footer = dialog.querySelector(".modal-footer");
                if (footer) {
                    footer.classList.add("d-none");
                }
            }
            this.observer = new IntersectionObserver((entries) => this.onVisible(entries), {
                // the window as root: the grid element is rendered again when the tab changes
                root: null,
                rootMargin: "300px",
            });
            this.observeCards();
        });
        onWillUnmount(() => this.observer?.disconnect());
        useEffect(() => {
            // cards change with the filters: observe the new ones
            void this.state.tab;
            void this.filteredDesigns.length;
            requestAnimationFrame(() => this.observeCards());
        });
    }

    get countries() {
        return [...new Set(this.state.designs.map((d) => d.country).filter(Boolean))];
    }

    get hasOwnLayouts() {
        return this.state.designs.some((d) => d.mine);
    }

    setTab(tab) {
        this.state.tab = tab;
        // the cards of the tab are rendered on the next frame: observe them then
        setTimeout(() => this.observeCards(), 100);
    }

    get filteredDesigns() {
        const search = this.state.search.trim().toLowerCase();
        const mine = this.state.tab === "mine";
        return this.state.designs.filter((design) => {
            if (design.mine !== mine) {
                return false;
            }
            if (mine) {
                return !search || design.name.toLowerCase().includes(search);
            }
            if (this.state.category !== "all" && !design.tags.includes(this.state.category)) {
                return false;
            }
            if (this.state.country && design.country !== this.state.country) {
                return false;
            }
            if (this.state.bwOnly && !design.tags.includes("B&W thermal")) {
                return false;
            }
            if (search && !`${design.name} ${design.tags.join(" ")} ${design.country || ""}`.toLowerCase().includes(search)) {
                return false;
            }
            return true;
        });
    }

    tagLabel(tag) {
        const labels = {
            Retail: _t("Retail"),
            Restaurant: _t("Restaurant"),
            Cafe: _t("Cafe"),
            Fashion: _t("Fashion"),
            Grocery: _t("Grocery"),
            "Tax invoice": _t("Tax invoice"),
            Country: _t("Country"),
            Bilingual: _t("Bilingual"),
            "B&W thermal": _t("B&W thermal"),
            "58mm": _t("58 mm"),
            "80mm": _t("80 mm"),
        };
        return labels[tag] || tag;
    }

    observeCards() {
        const root = this.rootRef.el;
        if (!root || !this.observer) {
            return;
        }
        for (const el of root.querySelectorAll(".o_om_gallery_thumb[data-design]")) {
            if (!this.requested.has(el.dataset.design)) {
                this.observer.observe(el);
            }
        }
    }

    onVisible(entries) {
        for (const entry of entries) {
            if (!entry.isIntersecting) {
                continue;
            }
            const key = entry.target.dataset.design;
            this.observer.unobserve(entry.target);
            if (!this.requested.has(key)) {
                this.requested.add(key);
                this.queue.push(key);
            }
        }
        if (this.queue.length && !this.timer) {
            this.timer = setTimeout(() => this.loadQueue(), 50);
        }
    }

    async loadQueue() {
        this.timer = null;
        const keys = this.queue.splice(0, 8);
        if (!keys.length) {
            return;
        }
        const data = await this.orm.call(MODEL, "om_gallery_previews", [keys, this.configId]);
        const previews = data.order ? await renderReceiptDocuments(this.env, data.order, data.options) : {};
        for (const key of keys) {
            this.state.previews[key] = previews[key] || "";
        }
        if (this.queue.length) {
            this.loadQueue();
        }
    }

    previewKey(design) {
        return design.key;
    }

    setCategory(category) {
        this.state.category = category;
    }

    async choose(design) {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            const action = await this.orm.call(MODEL, "om_gallery_use", [design.key, this.configId]);
            await this.actionService.doAction(action);
        } finally {
            this.state.busy = false;
        }
    }

    onCardKeydown(ev, design) {
        if (ev.key === "Enter" || ev.key === " ") {
            ev.preventDefault();
            this.choose(design);
        }
    }
}

OmReceiptGallery.template = "om_pos_receipt_designer.ReceiptGallery";

registry.category("actions").add("om_receipt_gallery", OmReceiptGallery);

/** Receipt layouts list: "New" opens the design gallery instead of an empty form. */
export class OmReceiptLayoutListController extends ListController {
    async createRecord() {
        return this.actionService.doAction({
            type: "ir.actions.client",
            tag: "om_receipt_gallery",
            name: _t("Choose a receipt design"),
            target: "new",
            context: { dialog_size: "extra-large" },
        });
    }
}

registry.category("views").add("om_receipt_layout_list", {
    ...listView,
    Controller: OmReceiptLayoutListController,
});
