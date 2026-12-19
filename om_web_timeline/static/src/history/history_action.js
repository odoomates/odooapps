import { Component, onWillStart, proxy, signal, useProps } from "@odoo/owl";

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { KeepLast } from "@web/core/utils/concurrency";
import { useService } from "@web/core/utils/hooks";
import { useDebounced } from "@web/core/utils/timing";
import { useSetupAction } from "@web/search/action_hook";
import { ControlPanel } from "@web/search/control_panel/control_panel";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

import { TimelineFeed } from "../feed/timeline_feed";
import { TimelineScales } from "../feed/timeline_scales";
import {
    badgeClass,
    formatAmount,
    formatEventDate,
    groupByPeriod,
    parseEventDate,
} from "../feed/timeline_utils";

const PAGE = 40;

/**
 * History of a contact: the events of all the timeline sources (documents, messages, done
 * activities) of the contact and its child contacts, newest first, with filters by source, dates
 * and text.
 */
export class TimelineHistory extends Component {
    static template = "om_web_timeline.TimelineHistory";
    static components = { ControlPanel, TimelineFeed, TimelineScales };
    static displayName = _t("History");

    props = useProps(standardActionServiceProps);

    rootRef = signal.ref();

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        const restored = this.props.state?.timelineState || {};
        this.partnerId = this.props.action.context?.active_id || this.props.action.params?.partner_id || false;
        this.state = proxy({
            partner: null,
            sources: [],
            // ids of the sources shown, all when empty
            selected: restored.selected || [],
            search: restored.search || "",
            dateFrom: restored.dateFrom || "",
            dateTo: restored.dateTo || "",
            scale: restored.scale || "month",
            events: [],
            cursor: null,
            hasMore: false,
            loading: false,
        });
        this.restoredCount = restored.count || 0;
        this.keepLast = new KeepLast();
        this.reloadSoon = useDebounced(() => this.reload(), 400);
        useSetupAction({
            rootRef: this.rootRef,
            getLocalState: () => ({
                timelineState: {
                    selected: this.state.selected,
                    search: this.state.search,
                    dateFrom: this.state.dateFrom,
                    dateTo: this.state.dateTo,
                    scale: this.state.scale,
                    count: this.state.events.length,
                },
            }),
        });
        onWillStart(async () => {
            if (!this.partnerId) {
                return;
            }
            const result = await this.orm.call("om.timeline.source", "get_timeline_sources", [this.partnerId]);
            this.state.partner = result.partner;
            this.state.sources = result.sources;
            const known = new Set(result.sources.map((source) => source.id));
            this.state.selected = this.state.selected.filter((id) => known.has(id));
            // back from a record: the same events as before
            await this.fetch(false, Math.max(PAGE, Math.min(this.restoredCount, 200)));
        });
    }

    get sourcesById() {
        return Object.fromEntries(this.state.sources.map((source) => [source.id, source]));
    }

    get periods() {
        const sources = this.sourcesById;
        const events = this.state.events.map((raw) => this.toEntry(raw, sources[raw.source_id]));
        return groupByPeriod(events, this.state.scale);
    }

    /** Filter chips: the sources with events, and the selected ones. */
    get visibleSources() {
        return this.state.sources.filter((source) => source.count || this.isSelected(source));
    }

    get totalCount() {
        return this.state.sources.reduce((total, source) => total + source.count, 0);
    }

    toEntry(raw, source) {
        const date = parseEventDate(raw.date, raw.date_type);
        return {
            id: raw.key.join("-"),
            raw,
            date,
            dateText: formatEventDate(date, raw.date_type),
            icon: source?.icon || "history",
            source: source?.name || "",
            title: raw.title,
            summary: raw.summary,
            author: raw.author,
            amountText: raw.amount !== false ? formatAmount(raw.amount, raw.currency_id) : "",
            badge: raw.state ? { label: raw.state.label, cls: badgeClass(raw.state.value) } : null,
            fields: [],
            canOpen: Boolean(raw.open_model || (raw.model !== "mail.message" && raw.res_id)),
        };
    }

    // -------------------------------------------------------------------------
    // Data
    // -------------------------------------------------------------------------

    async fetch(append, limit = PAGE) {
        this.state.loading = true;
        try {
            const result = await this.keepLast.add(
                this.orm.call("om.timeline.source", "get_timeline_events", [this.partnerId], {
                    source_ids: this.state.selected.length ? this.state.selected : null,
                    date_from: this.state.dateFrom || null,
                    date_to: this.state.dateTo || null,
                    search: this.state.search.trim() || null,
                    cursor: append ? this.state.cursor : null,
                    limit,
                })
            );
            this.state.events = append ? [...this.state.events, ...result.events] : result.events;
            this.state.cursor = result.cursor;
            this.state.hasMore = result.has_more;
        } finally {
            this.state.loading = false;
        }
    }

    reload() {
        return this.fetch(false);
    }

    loadMore() {
        return this.fetch(true);
    }

    // -------------------------------------------------------------------------
    // Filters
    // -------------------------------------------------------------------------

    isSelected(source) {
        return this.state.selected.includes(source.id);
    }

    toggleSource(source) {
        const selected = this.state.selected;
        this.state.selected = selected.includes(source.id)
            ? selected.filter((id) => id !== source.id)
            : [...selected, source.id];
        this.reload();
    }

    showAllSources() {
        this.state.selected = [];
        this.reload();
    }

    onSearchInput(ev) {
        this.state.search = ev.target.value;
        this.reloadSoon();
    }

    onDateChange(name, ev) {
        this.state[name] = ev.target.value || "";
        this.reload();
    }

    clearFilters() {
        Object.assign(this.state, { selected: [], search: "", dateFrom: "", dateTo: "" });
        this.reload();
    }

    get hasFilters() {
        const { selected, search, dateFrom, dateTo } = this.state;
        return Boolean(selected.length || search || dateFrom || dateTo);
    }

    setScale(scale) {
        this.state.scale = scale;
    }

    // -------------------------------------------------------------------------
    // Open
    // -------------------------------------------------------------------------

    async openEvent(entry) {
        const raw = entry.raw;
        const resModel = raw.open_model || raw.model;
        const resId = raw.open_model ? raw.open_res_id : raw.res_id;
        await this.actionService.doAction({
            type: "ir.actions.act_window",
            res_model: resModel,
            res_id: resId,
            views: [[false, "form"]],
            target: "current",
        });
    }

    openPartner() {
        return this.actionService.doAction({
            type: "ir.actions.act_window",
            res_model: "res.partner",
            res_id: this.partnerId,
            views: [[false, "form"]],
            target: "current",
        });
    }
}

registry.category("actions").add("om_timeline_history", TimelineHistory);
