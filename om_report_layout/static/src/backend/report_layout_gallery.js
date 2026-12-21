/** @odoo-module **/

import { Component, onMounted, onWillStart, onWillUnmount, useEffect, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";
import { listView } from "@web/views/list/list_view";
import { ListController } from "@web/views/list/list_controller";
import { formView } from "@web/views/form/form_view";
import { FormController } from "@web/views/form/form_controller";
import { pageCss, updatePageCount } from "./report_layout_preview";

const MODEL = "om.report.layout";
// page width of the previews (A4 at 96 dpi) and height shown on a card: the header, the start of the
// document (cut) and the footer
const PAGE_WIDTH = 794;
// previews are asked in a few calls at a time, a few designs per call
const PARALLEL_CALLS = 3;
const KEYS_PER_CALL = 2;
const CARD_HEIGHT = 640;

const TAG_ORDER = ["Classic", "Modern", "Minimal", "Colour", "Letterhead", "Pre-printed", "Business", "RTL"];

/**
 * Gallery of the ready-made designs of the module: each card shows the first page of a real
 * document printed with the design, rendered by the server from the design values in memory.
 * Previews load when a card scrolls into view. Choosing a card creates a layout and opens it.
 */
export class OmReportLayoutGallery extends Component {
    static template = "om_report_layout.Gallery";
    static props = ["*"];

    setup() {
        this.rootRef = useRef("root");
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.state = useState({ designs: [], previews: {}, tag: "all", search: "", busy: false });
        this.requested = new Set();
        this.queue = [];
        this.running = 0;
        this.restQueued = false;
        onWillStart(async () => {
            this.state.designs = await this.orm.call(MODEL, "om_gallery_designs", []);
        });
        onMounted(() => {
            this.observer = new IntersectionObserver((entries) => this.onVisible(entries), {
                root: null,
                rootMargin: "300px",
            });
            this.observeCards();
            // the pages are scaled to the width of the cards
            this.resizeObserver = new ResizeObserver(() => this.applyScale());
            this.resizeObserver.observe(this.rootRef.el);
            this.applyScale();
        });
        onWillUnmount(() => {
            this.unmounted = true;
            this.observer?.disconnect();
            this.resizeObserver?.disconnect();
            clearTimeout(this.timer);
        });
        useEffect(
            () => {
                requestAnimationFrame(() => this.observeCards());
            },
            () => [this.filteredDesigns.length]
        );
    }

    applyScale() {
        const root = this.rootRef.el;
        const thumb = root?.querySelector(".o_om_rl_gallery_thumb");
        if (!root || !thumb || !thumb.clientWidth) {
            return;
        }
        root.style.setProperty("--om-rl-scale", String(thumb.clientWidth / PAGE_WIDTH));
    }

    get tags() {
        const tags = new Set(this.state.designs.flatMap((d) => d.tags));
        const known = TAG_ORDER.filter((tag) => tags.has(tag));
        return [...known, ...[...tags].filter((tag) => !TAG_ORDER.includes(tag)).sort()];
    }

    get filteredDesigns() {
        const search = this.state.search.trim().toLowerCase();
        return this.state.designs.filter((design) => {
            if (this.state.tag !== "all" && !design.tags.includes(this.state.tag)) {
                return false;
            }
            const text = `${design.name} ${design.description} ${design.tags.join(" ")}`.toLowerCase();
            return !search || text.includes(search);
        });
    }

    get showBlank() {
        return this.state.tag === "all" && !this.state.search.trim();
    }

    tagLabel(tag) {
        const labels = {
            Classic: _t("Classic"),
            Modern: _t("Modern"),
            Minimal: _t("Minimal"),
            Colour: _t("Colour"),
            Letterhead: _t("Letterhead"),
            "Pre-printed": _t("Pre-printed"),
            Business: _t("Business"),
            RTL: _t("Right to left"),
        };
        return labels[tag] || tag;
    }

    observeCards() {
        const root = this.rootRef.el;
        if (!root || !this.observer) {
            return;
        }
        for (const el of root.querySelectorAll(".o_om_rl_gallery_thumb[data-design]")) {
            if (!this.requested.has(el.dataset.design)) {
                this.observer.observe(el);
            }
        }
    }

    onVisible(entries) {
        const visible = [];
        for (const entry of entries) {
            if (!entry.isIntersecting) {
                continue;
            }
            this.observer.unobserve(entry.target);
            visible.push(entry.target.dataset.design);
        }
        this.request(visible, true);
    }

    /** Queue previews: the visible cards first, the other designs after them. */
    request(keys, first = false) {
        const fresh = keys.filter((key) => !this.requested.has(key));
        for (const key of fresh) {
            this.requested.add(key);
        }
        if (first) {
            this.queue.unshift(...fresh);
        } else {
            this.queue.push(...fresh);
        }
        if (this.queue.length && !this.timer) {
            this.timer = setTimeout(() => this.startLoading(), 30);
        }
    }

    startLoading() {
        this.timer = null;
        for (let i = this.running; i < PARALLEL_CALLS; i++) {
            this.loadNext();
        }
    }

    async loadNext() {
        const keys = this.queue.splice(0, KEYS_PER_CALL);
        if (!keys.length || this.unmounted) {
            if (!this.running && !this.queue.length && !this.restQueued && !this.unmounted) {
                // the visible cards are done: the other designs, for scrolling and filtering
                this.restQueued = true;
                this.request(this.state.designs.map((d) => d.key));
            }
            return;
        }
        this.running++;
        try {
            const previews = await this.orm.silent.call(MODEL, "om_gallery_previews", [keys]);
            for (const key of keys) {
                this.state.previews[key] = previews[key] || "";
            }
        } finally {
            this.running--;
        }
        this.loadNext();
    }

    onFrameLoad(ev) {
        const doc = ev.target.contentDocument;
        if (doc?.head && !doc.querySelector("style.o_om_rl_page_css")) {
            const style = doc.createElement("style");
            style.className = "o_om_rl_page_css";
            style.textContent = pageCss(PAGE_WIDTH, CARD_HEIGHT);
            doc.head.appendChild(style);
            updatePageCount(doc);
        }
    }

    async choose(key) {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            const action = await this.orm.call(MODEL, "om_gallery_use", [key]);
            await this.actionService.doAction(action);
        } finally {
            this.state.busy = false;
        }
    }

    onCardKeydown(ev, key) {
        if (ev.key === "Enter" || ev.key === " ") {
            ev.preventDefault();
            this.choose(key);
        }
    }
}

registry.category("actions").add("om_report_layout_gallery", OmReportLayoutGallery);

function openGallery(actionService) {
    return actionService.doAction({
        type: "ir.actions.client",
        tag: "om_report_layout_gallery",
        name: _t("Start from a design"),
        target: "new",
        context: { dialog_size: "extra-large" },
    });
}

/** Report layouts list: "New" opens the gallery of designs instead of an empty form. */
export class OmReportLayoutListController extends ListController {
    async createRecord() {
        return openGallery(this.actionService);
    }

    async onClickImport() {
        return this.actionService.doAction("om_report_layout.action_om_report_layout_import", {
            onClose: () => this.model.load(),
        });
    }
}

registry.category("views").add("om_report_layout_list", {
    ...listView,
    Controller: OmReportLayoutListController,
    buttonTemplate: "om_report_layout.ListView.Buttons",
});

/** Report layout form: "New" saves the layout and opens the gallery of designs. */
export class OmReportLayoutFormController extends FormController {
    async create() {
        await this.model.root.askChanges();
        let saved = true;
        if (this.model.root.isDirty) {
            saved = await this.model.root.save({ stayInEdition: true, useSaveErrorDialog: true });
        }
        if (saved) {
            return openGallery(this.env.services.action);
        }
    }
}

registry.category("views").add("om_report_layout_form", {
    ...formView,
    Controller: OmReportLayoutFormController,
});
