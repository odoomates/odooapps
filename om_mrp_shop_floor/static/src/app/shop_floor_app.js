import { Component, markup, onMounted, onWillStart, onWillUnmount, proxy, signal, usePlugin, useProps } from "@odoo/owl";
import { BarcodePlugin } from "@barcodes/barcode_plugin";
import { BusPlugin } from "@bus/services/bus_plugin";
import { BarcodeVideoScanner, isBarcodeScannerSupported } from "@web/core/barcode/barcode_video_scanner";
import { browser } from "@web/core/browser/browser";
import { deserializeDateTime, formatDateTime } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useBus, useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";
import { playSound, unlockSounds } from "./sounds";

const MODEL = "om.mrp.shop.floor";
const WORKCENTER_KEY = "om_mrp_shop_floor.workcenter";
const MUTE_KEY = "om_mrp_shop_floor.muted";
const REFRESH_DELAY = 600;
const POLL_DELAY = 60000;

/**
 * The Shop Floor screen: choose a work centre, its jobs, one job. The server does every action and
 * sends back the job; the other tablets are told by the bus and read it again.
 */
export class ShopFloorApp extends Component {
    static template = "om_mrp_shop_floor.App";
    static components = { BarcodeVideoScanner };

    props = useProps(standardActionServiceProps);
    manualRef = signal.ref();

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.barcode = usePlugin(BarcodePlugin);
        this.bus = usePlugin(BusPlugin);
        this.cameraSupported = isBarcodeScannerSupported();
        this.state = proxy({
            screen: "home",
            home: null,
            board: null,
            job: null,
            feedback: null,
            busy: false,
            dialog: null,
            target: null,
            camera: false,
            search: "",
            manual: "",
            now: Date.now(),
            muted: browser.localStorage.getItem(MUTE_KEY) === "1",
        });
        this.labels = {
            made: _t("Quantity made"),
            recorded: _t("Recorded"),
            confirm: _t("Confirm"),
            noLot: _t("No lot"),
        };
        this.settings = { block_reasons: [], scrap_reasons: [] };
        this.workcenterId = null;
        this.queue = Promise.resolve();

        useBus(this.barcode.bus, "barcode_scanned", (ev) => this.onScan(ev.detail.barcode));
        this.onBusMessage = (payload) => this.onRemoteChange(payload);
        onWillStart(async () => {
            this.settings = await this.orm.call(MODEL, "get_settings", []);
            await this.restoreWorkcenter();
        });
        onMounted(() => {
            this.bus.subscribe("om_mrp_shop_floor", this.onBusMessage);
            this.bus.start();
            this.clock = setInterval(() => (this.state.now = Date.now()), 1000);
            this.poll = setInterval(() => this.refresh(), POLL_DELAY);
            browser.addEventListener("pointerdown", unlockSounds, { once: true });
        });
        onWillUnmount(() => {
            this.bus.unsubscribe("om_mrp_shop_floor", this.onBusMessage);
            clearInterval(this.clock);
            clearInterval(this.poll);
            clearTimeout(this.refreshTimer);
            clearTimeout(this.searchTimer);
            browser.removeEventListener("pointerdown", unlockSounds);
        });
    }

    // ------------------------------------------------------------------
    // Server
    // ------------------------------------------------------------------

    /** Extra context of the calls: a bridge says here who is working. */
    get callContext() {
        return {};
    }

    async read(method, args) {
        return this.orm.call(MODEL, method, args, { context: this.callContext });
    }

    /** An action of the operator: one at a time, then show what the server answers. */
    async run(method, args) {
        if (this.state.busy) {
            return null;
        }
        this.state.busy = true;
        this.state.feedback = null;
        try {
            const result = await this.read(method, args);
            await this.apply(result);
            return result;
        } catch (error) {
            this.showError(error);
            return null;
        } finally {
            this.state.busy = false;
        }
    }

    runJob(method, ...args) {
        const job = this.state.job;
        return this.run(method, [job.kind, job.id, ...args]);
    }

    async apply(result) {
        if (!result) {
            return;
        }
        if (result.message) {
            this.show(result);
        }
        if (result.job) {
            this.setJob(result.job);
        }
        if (result.target) {
            this.askLot(result.target);
        }
        if (result.closed) {
            await this.leaveJob();
        }
        if (result.done) {
            this.state.dialog = { type: "done", message: result.message, ...result.done };
        }
        if (result.action) {
            await this.action.doAction(result.action, { onClose: () => this.refresh() });
        }
    }

    show(feedback) {
        this.state.feedback = { type: feedback.type, message: feedback.message };
        if (!this.state.muted) {
            playSound(feedback.type);
        }
        clearTimeout(this.feedbackTimer);
        if (feedback.type !== "error" && feedback.type !== "warning") {
            this.feedbackTimer = setTimeout(() => (this.state.feedback = null), 6000);
        }
    }

    showError(error) {
        this.show({ type: "error", message: error?.data?.message || error?.message || String(error) });
    }

    onRemoteChange(payload) {
        const ids = payload.workcenter_ids || [];
        const here = this.state.screen === "home" || !this.workcenterId || ids.includes(this.workcenterId);
        const onJob = this.state.screen === "job" && ids.includes(this.state.job?.workcenter?.id);
        if (here || onJob) {
            clearTimeout(this.refreshTimer);
            this.refreshTimer = setTimeout(() => this.refresh(), REFRESH_DELAY);
        }
    }

    /** Read the screen again, unless the operator is in the middle of an action. */
    async refresh() {
        if (this.state.busy) {
            clearTimeout(this.refreshTimer);
            this.refreshTimer = setTimeout(() => this.refresh(), REFRESH_DELAY);
            return;
        }
        const { screen, job } = this.state;
        try {
            if (screen === "home") {
                this.state.home = await this.read("get_home", []);
            } else if (screen === "board") {
                await this.loadBoard();
            } else if (screen === "job") {
                const data = await this.read("get_job", [job.kind, job.id]);
                if (this.state.busy || this.state.screen !== "job" || this.state.job?.id !== job.id) {
                    return;
                }
                if (data) {
                    this.setJob(data);
                } else {
                    this.show({ type: "warning", message: _t("%s was finished on another screen.", job.name || job.order) });
                    this.state.dialog = null;
                    await this.leaveJob();
                }
            }
        } catch {
            // no connection: the next message or the next poll reads it again
        }
    }

    // ------------------------------------------------------------------
    // Work centres
    // ------------------------------------------------------------------

    async restoreWorkcenter() {
        const asked = this.props.action.context?.om_shop_floor_workcenter_id;
        const stored = browser.localStorage.getItem(WORKCENTER_KEY);
        if (asked || (stored !== null && stored !== "")) {
            this.workcenterId = Number(asked || stored);
            await this.loadBoard();
            if (this.state.board.workcenter || !this.workcenterId) {
                this.state.screen = "board";
                return;
            }
        }
        await this.goHome();
    }

    async goHome() {
        this.state.home = await this.read("get_home", []);
        this.state.screen = "home";
        this.state.board = null;
        this.state.job = null;
        this.workcenterId = null;
        browser.localStorage.removeItem(WORKCENTER_KEY);
    }

    /** Back to the other apps: the screen hides the menus. */
    exit() {
        browser.location.href = "/odoo";
    }

    async openWorkcenter(workcenterId) {
        this.workcenterId = workcenterId;
        this.state.search = "";
        await this.loadBoard();
        browser.localStorage.setItem(WORKCENTER_KEY, String(workcenterId));
        this.state.screen = "board";
        this.state.job = null;
    }

    /** The reasons: one tap blocks the work centre. */
    openBlock() {
        this.state.dialog = { type: "block", description: "" };
    }

    async block(reasonId) {
        const description = this.state.dialog.description;
        this.state.dialog = null;
        await this.run("block", [this.currentWorkcenter.id, reasonId, description]);
        await this.refresh();
    }

    async unblock() {
        await this.run("unblock", [this.currentWorkcenter.id]);
        await this.refresh();
    }

    get currentWorkcenter() {
        return this.state.screen === "job" ? this.state.job?.workcenter : this.state.board?.workcenter;
    }

    // ------------------------------------------------------------------
    // Board
    // ------------------------------------------------------------------

    async loadBoard() {
        const board = await this.read("get_board", [this.workcenterId || false, this.state.search]);
        board.receivedAt = Date.now();
        this.state.board = board;
    }

    get groups() {
        const groups = [
            { key: "running", name: _t("Started"), statuses: ["running", "paused", "progress"] },
            { key: "ready", name: _t("Ready"), statuses: ["ready"] },
            { key: "to_close", name: _t("To close"), statuses: ["to_close"] },
            { key: "waiting", name: _t("Waiting for another operation"), statuses: ["waiting"] },
        ];
        for (const group of groups) {
            group.jobs = this.state.board.jobs.filter((job) => group.statuses.includes(job.status));
        }
        return groups.filter((group) => group.jobs.length);
    }

    statusLabel(status) {
        return {
            running: _t("Running"),
            paused: _t("Paused"),
            progress: _t("In progress"),
            ready: _t("Ready"),
            waiting: _t("Waiting"),
            to_close: _t("To close"),
        }[status];
    }

    onSearch(ev) {
        this.state.search = ev.target.value;
        clearTimeout(this.searchTimer);
        this.searchTimer = setTimeout(() => this.loadBoard(), 300);
    }

    // ------------------------------------------------------------------
    // Job
    // ------------------------------------------------------------------

    setJob(job) {
        job.receivedAt = Date.now();
        this.state.job = job;
    }

    async openJob(kind, id) {
        const job = await this.read("get_job", [kind, id]);
        if (!job) {
            return this.refresh();
        }
        this.setJob(job);
        this.state.target = null;
        this.state.dialog = null;
        this.state.screen = "job";
    }

    async leaveJob() {
        this.state.target = null;
        this.state.camera = false;
        if (this.workcenterId === null) {
            return this.goHome();
        }
        // the job stays until the other screen is ready: the template still reads it
        await this.loadBoard();
        this.state.screen = "board";
        this.state.job = null;
    }

    /** Seconds of work, counted on from what the server sent. */
    elapsed(job, receivedAt) {
        const running = job.status === "running" ? (this.state.now - receivedAt) / 1000 : 0;
        return Math.max(0, job.duration * 60 + Math.max(0, running));
    }

    clockText(seconds) {
        const total = Math.floor(seconds);
        const pad = (value) => String(value).padStart(2, "0");
        return `${pad(Math.floor(total / 3600))}:${pad(Math.floor(total / 60) % 60)}:${pad(total % 60)}`;
    }

    isOvertime(job, receivedAt) {
        return job.expected > 0 && this.elapsed(job, receivedAt) > job.expected * 60;
    }

    get progressWidth() {
        const job = this.state.job;
        if (!job.expected) {
            return 0;
        }
        return Math.min(100, (this.elapsed(job, job.receivedAt) / (job.expected * 60)) * 100);
    }

    get started() {
        return ["running", "paused", "progress", "to_close"].includes(this.state.job.status);
    }

    get finishLabel() {
        return this.state.job.last ? _t("Finish Order") : _t("Finish");
    }

    get shownQty() {
        const job = this.state.job;
        return job.continuous ? job.qty_produced : job.qty_producing;
    }

    get serialsDrive() {
        const job = this.state.job;
        return job.tracking === "serial" && job.last && job.lots.length > 0;
    }

    fmt(value) {
        return String(Math.round(Number(value || 0) * 10000) / 10000);
    }

    when(value) {
        return value ? formatDateTime(deserializeDateTime(value)) : "";
    }

    html(value) {
        return markup(value || "");
    }

    start() {
        return this.runJob("start");
    }

    pause() {
        return this.runJob("pause");
    }

    stopEveryone() {
        this.state.dialog = null;
        return this.runJob("pause", true);
    }

    /** Finish, then answer the questions of Manufacturing one after the other. */
    async finish(close = true, answers = []) {
        const job = this.state.job;
        const result = await this.run("finish", [job.kind, job.id, job.token, close, answers]);
        if (result?.ask) {
            this.state.dialog = { type: "ask", close, answers, ...result.ask };
        }
    }

    answer(value) {
        const { close, answers } = this.state.dialog;
        this.state.dialog = null;
        return this.finish(close, [...answers, value]);
    }

    finishOnly() {
        this.state.dialog = null;
        return this.finish(false);
    }

    // ------------------------------------------------------------------
    // Numbers: one keypad for every quantity
    // ------------------------------------------------------------------

    openKeypad({ title, unit = "", value = "", hint = "", onSave }) {
        this.keypadSave = onSave;
        this.state.dialog = {
            type: "keypad", title, unit, hint,
            value: value === "" ? "" : this.fmt(value),
            fresh: true,
        };
    }

    keypadPress(key) {
        const dialog = this.state.dialog;
        let value = dialog.fresh ? "" : dialog.value;
        if (key === "back") {
            value = dialog.value.slice(0, -1);
        } else if (key === ".") {
            value = value.includes(".") ? value : `${value || "0"}.`;
        } else {
            value += key;
        }
        dialog.value = value;
        dialog.fresh = false;
    }

    onKeypadInput(ev) {
        this.state.dialog.value = ev.target.value.replace(",", ".");
        this.state.dialog.fresh = false;
    }

    onKeypadKey(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.keypadConfirm();
        }
    }

    async keypadConfirm() {
        const text = this.state.dialog.value.trim();
        if (text === "" || Number.isNaN(Number(text))) {
            this.show({ type: "error", message: _t("Enter a number.") });
            return;
        }
        this.state.dialog = null;
        await this.keypadSave(Number(text));
    }

    editQty() {
        const job = this.state.job;
        this.openKeypad({
            title: job.continuous ? _t("Quantity to add") : _t("Quantity made"),
            unit: job.uom,
            value: job.continuous ? "" : job.qty_producing,
            hint: _t("Planned: %s", this.fmt(job.planned_qty)),
            onSave: (qty) => this.runJob("set_qty", job.token, qty),
        });
    }

    stepQty(delta) {
        const job = this.state.job;
        return this.runJob("set_qty", job.token, job.continuous ? delta : job.qty_producing + delta);
    }

    editComponent(component) {
        const token = this.state.job.token;
        if (component.tracking !== "none") {
            return this.askLot(component.id);
        }
        this.openKeypad({
            title: component.product,
            unit: component.uom,
            value: component.picked ? component.recorded : component.planned,
            hint: _t("Planned: %s", this.fmt(component.planned)),
            onSave: (qty) => this.runJob("set_component", token, component.id, qty),
        });
    }

    /** One tap: the planned quantity was used; again: to confirm. */
    toggleComponent(component) {
        const token = this.state.job.token;
        if (component.picked) {
            return this.runJob("reset_component", token, component.id);
        }
        return this.runJob("set_component", token, component.id, component.planned);
    }

    editLotLine(line) {
        const token = this.state.job.token;
        this.openKeypad({
            title: line.lot,
            unit: line.uom,
            value: line.qty,
            hint: _t("Zero takes it off the order"),
            onSave: (qty) => this.runJob("set_lot_qty", token, line.id, qty),
        });
    }

    removeLotLine(line) {
        return this.runJob("set_lot_qty", this.state.job.token, line.id, 0);
    }

    takeLotLine(component, line) {
        return this.runJob("add_component_lot", component.id, line.lot);
    }

    // ------------------------------------------------------------------
    // Lots
    // ------------------------------------------------------------------

    /** The next scan is the lot of this component, or of the finished product ("finished"). */
    askLot(target) {
        this.state.target = target;
        this.state.manual = "";
        browser.setTimeout(() => {
            // a touch screen would cover the order with its keyboard: the field is focused on demand there
            if (!browser.matchMedia("(pointer: coarse)").matches) {
                this.manualRef()?.focus();
            }
        });
    }

    get targetName() {
        const { target, job } = this.state;
        if (!target || !job) {
            return "";
        }
        return target === "finished"
            ? job.product
            : job.components.find((component) => component.id === target)?.product || "";
    }

    cancelTarget() {
        this.state.target = null;
    }

    generateLots() {
        return this.runJob("generate_finished_lots");
    }

    removeLot(lot) {
        return this.runJob("remove_finished_lot", lot.id);
    }

    /** Asking goes on as long as the component, or the product, misses lots. */
    get targetMissing() {
        const { target, job } = this.state;
        if (target === "finished") {
            return job.tracking === "serial" ? job.lots.length < job.planned_qty : !job.lots.length;
        }
        const component = job.components.find((line) => line.id === target);
        return Boolean(component) && component.recorded < component.planned;
    }

    // ------------------------------------------------------------------
    // Scans
    // ------------------------------------------------------------------

    onScan(barcode) {
        this.queue = this.queue.then(() => this.scan(barcode)).catch((error) => this.showError(error));
        return this.queue;
    }

    /** A question waits for its answer. */
    get scansHeld() {
        return Boolean(this.state.dialog || document.querySelector(".o_dialog"));
    }

    async scan(barcode) {
        if (this.state.dialog?.type === "done") {
            this.state.dialog = null;
        }
        if (this.scansHeld) {
            return;
        }
        while (this.state.busy) {
            await new Promise((resolve) => setTimeout(resolve, 50));
        }
        return this.processScan(barcode);
    }

    async processScan(barcode) {
        const { job, target } = this.state;
        const onJob = this.state.screen === "job";
        const result = await this.run("scan", [barcode, onJob ? job.kind : false, onJob ? job.id : false, onJob && target || false]);
        if (!result) {
            return;
        }
        if (result.open) {
            if (result.workcenter_id && this.workcenterId === null) {
                await this.openWorkcenter(result.workcenter_id);
            }
            await this.openJob(result.open.kind, result.open.id);
        } else if (result.workcenter_id) {
            await this.openWorkcenter(result.workcenter_id);
        } else if (target && this.state.job && result.type === "success" && !this.targetMissing) {
            this.state.target = null;
        }
    }

    onManualInput(ev) {
        this.state.manual = ev.target.value;
    }

    onManualKey(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.submitManual();
        }
    }

    submitManual() {
        const value = this.state.manual.trim();
        this.state.manual = "";
        return value ? this.onScan(value) : undefined;
    }

    toggleCamera() {
        this.state.camera = !this.state.camera;
    }

    onCameraError(error) {
        this.state.camera = false;
        this.show({ type: "error", message: error?.message || _t("The camera could not start.") });
    }

    // ------------------------------------------------------------------
    // Steps
    // ------------------------------------------------------------------

    async tapStep(step) {
        if (step.key) {
            const action = await this.read("open_step", [this.state.job.kind, this.state.job.id, step.key]);
            if (action) {
                await this.action.doAction(action, { onClose: () => this.refresh() });
            }
            return;
        }
        if (step.kind === "tick") {
            return this.runJob("set_step", step.id, !step.done);
        }
        if (step.kind === "number") {
            return this.openKeypad({
                title: step.name,
                unit: step.unit,
                value: step.done ? step.value : "",
                onSave: (value) => this.runJob("set_step", step.id, String(value)),
            });
        }
        if (step.kind === "text") {
            this.state.dialog = { type: "text", step, value: step.value };
        }
    }

    saveText() {
        const { step, value } = this.state.dialog;
        this.state.dialog = null;
        return this.runJob("set_step", step.id, value);
    }

    onDialogText(ev, name) {
        this.state.dialog[name] = ev.target.value;
    }

    openPicture(step) {
        this.state.dialog = { type: "picture", title: step.name, src: step.image };
    }

    openDocument(step) {
        const file = encodeURIComponent(step.document);
        this.state.dialog = { type: "document", title: step.name, src: `/web/static/lib/pdfjs/web/viewer.html?file=${file}` };
    }

    // ------------------------------------------------------------------
    // Scrap, labels
    // ------------------------------------------------------------------

    openScrap() {
        this.state.dialog = { type: "scrap", component: null, qty: "1", lot: "", reasons: [] };
    }

    scrapComponent(component) {
        const dialog = this.state.dialog;
        dialog.component = component;
        dialog.lot = component.lines[0]?.lot || "";
    }

    toggleScrapReason(reasonId) {
        const reasons = this.state.dialog.reasons;
        this.state.dialog.reasons = reasons.includes(reasonId)
            ? reasons.filter((id) => id !== reasonId)
            : [...reasons, reasonId];
    }

    async confirmScrap() {
        const { component, qty, lot, reasons } = this.state.dialog;
        const value = Number(String(qty).replace(",", "."));
        if (Number.isNaN(value)) {
            this.show({ type: "error", message: _t("Enter a number.") });
            return;
        }
        const result = await this.runJob("scrap", component.id, value, reasons, lot);
        if (result && result.type !== "error") {
            this.state.dialog = null;
        }
    }

    async print(what, kind = this.state.job?.kind, id = this.state.job?.id) {
        try {
            const action = await this.read("print_report", [kind, id, what]);
            await this.action.doAction(action);
        } catch (error) {
            this.showError(error);
        }
    }

    openMenu() {
        this.state.dialog = { type: "menu" };
    }

    closeDialog() {
        this.state.dialog = null;
    }

    toggleMute() {
        this.state.muted = !this.state.muted;
        browser.localStorage.setItem(MUTE_KEY, this.state.muted ? "1" : "0");
    }
}

registry.category("actions").add("om_mrp_shop_floor.app", ShopFloorApp);
