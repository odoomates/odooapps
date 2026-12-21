/** @odoo-module **/

import { registry } from "@web/core/registry";
import { _lt } from "@web/core/l10n/translation";
import { useEffect, useService } from "@web/core/utils/hooks";
import FormController from "web.FormController";
import FormView from "web.FormView";
import ListController from "web.ListController";
import ListView from "web.ListView";
import { _t } from "web.core";
import viewRegistry from "web.view_registry";
import { pageCss, updatePageCount } from "./report_layout_preview";

const { Component } = owl;
const { onMounted, onWillStart, onWillUnmount, useRef, useState } = owl.hooks;

const MODEL = "om.report.layout";
// page width of the previews (A4 at 96 dpi) and height shown on a card: the header, the start of the
// document (cut) and the footer
const PAGE_WIDTH = 794;
// previews are asked in a few calls at a time, a few designs per call
const PARALLEL_CALLS = 3;
const KEYS_PER_CALL = 2;
const CARD_HEIGHT = 640;

const TAG_ORDER = ["Classic", "Modern", "Minimal", "Colour", "Letterhead", "Pre-printed", "Business", "RTL"];
const TAG_LABELS = {
    Classic: _lt("Classic"),
    Modern: _lt("Modern"),
    Minimal: _lt("Minimal"),
    Colour: _lt("Colour"),
    Letterhead: _lt("Letterhead"),
    "Pre-printed": _lt("Pre-printed"),
    Business: _lt("Business"),
    RTL: _lt("Right to left"),
};

/**
 * Gallery of the ready-made designs of the module: each card shows the first page of a real
 * document printed with the design, rendered by the server from the design values in memory.
 * Previews load when a card scrolls into view. Choosing a card creates a layout and opens it.
 */
export class OmReportLayoutGallery extends Component {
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
            if (this.observer) {
                this.observer.disconnect();
            }
            if (this.resizeObserver) {
                this.resizeObserver.disconnect();
            }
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
        const thumb = root && root.querySelector(".o_om_rl_gallery_thumb");
        if (!root || !thumb || !thumb.clientWidth) {
            return;
        }
        root.style.setProperty("--om-rl-scale", String(thumb.clientWidth / PAGE_WIDTH));
    }

    get tags() {
        const tags = new Set([].concat(...this.state.designs.map((d) => d.tags)));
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
        return TAG_LABELS[tag] ? TAG_LABELS[tag].toString() : tag;
    }

    tagClass(tag) {
        return this.state.tag === tag ? "btn-primary" : "btn-light";
    }

    setTag(tag) {
        this.state.tag = tag;
    }

    onSearch(ev) {
        this.state.search = ev.target.value;
    }

    hasPreview(key) {
        return Object.prototype.hasOwnProperty.call(this.state.previews, key);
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
            if (this.unmounted) {
                return;
            }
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
        if (doc && doc.head && !doc.querySelector("style.o_om_rl_page_css")) {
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
            if (!this.unmounted) {
                this.state.busy = false;
            }
        }
    }

    onCardKeydown(key, ev) {
        if (ev.key === "Enter" || ev.key === " ") {
            ev.preventDefault();
            this.choose(key);
        }
    }
}
OmReportLayoutGallery.template = "om_report_layout.Gallery";

registry.category("actions").add("om_report_layout_gallery", OmReportLayoutGallery);

function galleryAction() {
    return {
        type: "ir.actions.client",
        tag: "om_report_layout_gallery",
        name: _t("Start from a design"),
        target: "new",
        context: { dialog_size: "extra-large" },
    };
}

/** Report layouts list: "New" opens the gallery of designs instead of an empty form. */
export const OmReportLayoutListController = ListController.extend({
    renderButtons() {
        this._super(...arguments);
        if (this.$buttons) {
            const $import = $("<button/>", {
                type: "button",
                class: "btn btn-secondary o_om_rl_import",
                text: _t("Import"),
            });
            $import.on("click", () => this._onClickImport());
            this.$buttons.find(".o_list_button_add").after($import);
        }
    },

    _onCreateRecord(ev) {
        if (ev) {
            ev.stopPropagation();
        }
        return this.do_action(galleryAction());
    },

    _onClickImport() {
        return this.do_action("om_report_layout.action_om_report_layout_import", {
            on_close: () => this.reload(),
        });
    },
});

export const OmReportLayoutListView = ListView.extend({
    config: Object.assign({}, ListView.prototype.config, {
        Controller: OmReportLayoutListController,
    }),
});

viewRegistry.add("om_report_layout_list", OmReportLayoutListView);

/** Report layout form: "Create" opens the gallery of designs. */
export const OmReportLayoutFormController = FormController.extend({
    _onCreate() {
        return this.do_action(galleryAction());
    },
});

export const OmReportLayoutFormView = FormView.extend({
    config: Object.assign({}, FormView.prototype.config, {
        Controller: OmReportLayoutFormController,
    }),
});

viewRegistry.add("om_report_layout_form", OmReportLayoutFormView);
