import { onMounted, onWillUnmount } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { signalScan } from "@om_stock_barcode/app/feedback";
import { StockBarcodeApp } from "@om_stock_barcode/app/barcode_app";

// The other pickers of the batch: their scans show up without a scan of this one.
const REFRESH_DELAY = 20000;

patch(StockBarcodeApp.prototype, {
    setup() {
        super.setup();
        Object.assign(this.labels, {
            batchPicking: _t("Batch Picking"),
            promptBatches: _t("Scan a batch, or tap one"),
        });
        Object.assign(this.state, {
            batches: [],
            batchSearch: "",
            batch: null,
            batchState: {},
            batchOrder: null,
            batchLeftOnly: false,
            batchQuestion: null,
        });
        onMounted(() => {
            this.batchTimer = browser.setInterval(() => this.refreshBatch(), REFRESH_DELAY);
        });
        onWillUnmount(() => {
            browser.clearInterval(this.batchTimer);
            clearTimeout(this.batchSearchTimer);
        });
    },

    get settings() {
        return this.state.screen === "batch" && this.state.batch
            ? this.state.batch.settings
            : super.settings;
    },

    // ------------------------------------------------------------------
    // Navigation
    // ------------------------------------------------------------------

    async back() {
        const previous = this.history.at(-1);
        this.state.batchQuestion = null;
        if (previous === "batch_list") {
            await this.loadBatches();
        } else if (previous === "batch") {
            await this.loadBatch(this.state.batch.id);
            if (!this.state.batch) {
                return this.goHome();
            }
        }
        return super.back();
    },

    async goHome() {
        this.state.batchQuestion = null;
        return super.goHome();
    },

    async loadBatches() {
        const result = await this.call("get_batches", [this.state.batchSearch]);
        this.state.batches = result.batches;
    },

    async openBatchList() {
        this.state.batchSearch = "";
        await this.loadBatches();
        this.go("batch_list");
    },

    onBatchSearchInput(ev) {
        this.state.batchSearch = ev.target.value;
        clearTimeout(this.batchSearchTimer);
        this.batchSearchTimer = setTimeout(() => this.loadBatches(), 300);
    },

    async loadBatch(batchId) {
        this.state.batch = await this.call("get_batch", [batchId]);
    },

    async openBatch(batchId) {
        this.state.batchState = {};
        this.state.batchOrder = null;
        this.state.batchQuestion = null;
        await this.loadBatch(batchId);
        if (this.state.screen !== "batch") {
            this.go("batch");
        }
    },

    /** Not through `call`: no progress bar for something the user did not ask for. */
    async refreshBatch() {
        const busy = this.state.busy || this.state.editLine !== null || this.state.batchQuestion;
        if (this.state.screen !== "batch" || busy || document.visibilityState === "hidden") {
            return;
        }
        const scans = this.batchAnswers || 0;
        try {
            const batch = await this.orm.silent.call("om.stock.barcode", "get_batch", [
                this.state.batch.id,
            ]);
            // A scan answered in the meantime is newer than this.
            if (this.state.screen === "batch" && !this.state.busy && scans === (this.batchAnswers || 0)) {
                this.state.batch = batch;
            }
        } catch {
            // Offline for a moment: the next scan tells it.
        }
    },

    // ------------------------------------------------------------------
    // Scans
    // ------------------------------------------------------------------

    async processScan(barcode) {
        if (this.state.screen === "batch") {
            if (this.state.batchQuestion) {
                return;
            }
            this.state.done = null;
            return this.scanBatch(barcode);
        }
        return super.processScan(barcode);
    },

    async openResult(result, barcode) {
        if (result.open === "batch") {
            signalScan("location", this.soundOn);
            return this.openBatch(result.id);
        }
        return super.openResult(result, barcode);
    },

    async scanBatch(barcode) {
        const result = await this.call("batch_scan", [
            this.state.batch.id,
            barcode,
            this.state.batchState,
        ]);
        if (result.open) {
            return this.openResult(result, barcode);
        }
        this.applyBatchResult(result);
    },

    applyBatchResult(result) {
        this.batchAnswers = (this.batchAnswers || 0) + 1;
        if (result.state) {
            this.state.batchState = result.state;
        }
        if (result.batch) {
            this.state.batch = result.batch;
        }
        if (this.state.batchOrder && result.order_id && result.order_id !== this.state.batchOrder) {
            this.state.batchOrder = null;
        }
        if (result.line_id) {
            this.state.lastLine = result.line_id;
            this.scrollToLine(result.line_id);
        }
        this.show(result);
    },

    // ------------------------------------------------------------------
    // Screen
    // ------------------------------------------------------------------

    get batchSubtitle() {
        const batch = this.state.batch;
        return [batch.type, batch.user, batch.name].filter(Boolean).join(" - ");
    },

    /** The end of BATCH/WH/OUT/00012 tells the batches apart: the rest goes in the second line. */
    get batchTitle() {
        return this.state.batch.name.split("/").slice(-2).join("/");
    },

    get batchOrderData() {
        return this.state.batch.orders.find((order) => order.id === this.state.batchOrder);
    },

    get batchGroups() {
        const groups = [];
        let group;
        for (const line of this.state.batch.lines) {
            if (this.state.batchOrder && line.order !== this.state.batchOrder) {
                continue;
            }
            if (this.state.batchLeftOnly && line.complete && line.id !== this.state.lastLine) {
                continue;
            }
            const key = line.group ? line.group.id : 0;
            if (!group || group.key !== key) {
                group = { key, name: line.group ? line.group.name : "", lines: [] };
                groups.push(group);
            }
            group.lines.push(line);
        }
        return groups;
    },

    get batchMissing() {
        return this.state.batch.missing.filter(
            (move) => !this.state.batchOrder || move.order === this.state.batchOrder
        );
    },

    get batchPrompt() {
        const batch = this.state.batch;
        const bstate = this.state.batchState;
        if (bstate.pending_box) {
            return bstate.pending_box.box
                ? _t("Scan box %(box)s", { box: bstate.pending_box.box })
                : _t("Scan an empty box for %(order)s", { order: bstate.pending_box.order });
        }
        if (bstate.pending_product_id) {
            return _t("Scan the lot or serial number of %(product)s", {
                product: bstate.pending_product_name,
            });
        }
        const places = batch.settings.multi_location;
        if (batch.rules.source && batch.source_internal && places && !bstate.source_location_id) {
            return _t("Scan the source location");
        }
        if (batch.rules.dest && batch.dest_internal && places && batch.pending_dest) {
            return _t("Scan the destination location");
        }
        if (batch.progress.total && batch.progress.done === batch.progress.total) {
            return _t("All done: validate");
        }
        return _t("Scan a product");
    },

    orderColor(number) {
        return `o_om_barcode_order_${(number - 1) % 8}`;
    },

    toggleBatchOrder(orderId) {
        this.state.batchOrder = this.state.batchOrder === orderId ? null : orderId;
    },

    clearBatchState(...keys) {
        const bstate = { ...this.state.batchState };
        for (const key of keys) {
            delete bstate[key];
        }
        this.state.batchState = bstate;
        this.state.feedback = null;
    },

    // ------------------------------------------------------------------
    // Quantities
    // ------------------------------------------------------------------

    async setBatchQty(line, qty, { seen = null, delta = null } = {}) {
        const result = await this.call("batch_set_qty", [
            this.state.batch.id,
            line.id,
            qty,
            this.state.batchState,
            seen,
            delta,
        ]);
        this.applyBatchResult(result);
    },

    editBatchQty(line) {
        this.editQty(line.id, line.done);
    },

    async saveQty() {
        if (this.state.screen !== "batch" || this.state.editLine === null) {
            return super.saveQty();
        }
        const id = this.state.editLine;
        this.state.editLine = null;
        const raw = (this.state.editValue || "").replace(",", ".").trim();
        const value = Number(raw);
        if (Number.isNaN(value)) {
            return this.show({ type: "error", message: _t("Enter a number.") });
        }
        const seen = Number(this.state.editSeen || 0);
        if (value !== seen) {
            await this.setBatchQty({ id }, value, { seen });
        }
    },

    async newBox(order) {
        const result = await this.call("batch_new_box", [
            this.state.batch.id,
            order.id,
            this.state.batchState,
        ]);
        this.applyBatchResult(result);
    },

    // ------------------------------------------------------------------
    // Validation
    // ------------------------------------------------------------------

    async validateBatch(confirmed = false) {
        const batchId = this.state.batch.id;
        const refused = confirmed
            ? this.state.batchQuestion.filter((order) => order.ask && !order.backorder).map((o) => o.id)
            : [];
        this.state.batchQuestion = null;
        const result = await this.call("batch_validate", [
            batchId,
            this.state.batchState,
            confirmed,
            refused,
        ]);
        if (result.question) {
            this.applyBatchResult(result);
            this.state.batchQuestion = result.question;
            return;
        }
        if (result.action && !result.done) {
            this.applyBatchResult(result);
            await this.action.doAction(result.action, {
                onClose: async () => this.batchDone(await this.call("batch_result", [batchId, result.order_ids])),
            });
            return;
        }
        if (result.action) {
            await this.action.doAction(result.action);
        }
        return this.batchDone(result);
    },

    async batchDone(result) {
        if (!result.done) {
            return this.applyBatchResult(result);
        }
        this.state.camera = false;
        this.state.batchSearch = "";
        this.history = ["home"];
        await this.loadBatches();
        this.state.screen = "batch_list";
        this.state.batchState = {};
        this.state.done = result.message;
        this.show(result);
        this.state.feedback = null;
    },
});
