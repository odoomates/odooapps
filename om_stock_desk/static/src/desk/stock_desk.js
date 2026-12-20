import { Component, onWillStart, onWillUnmount, useExternalListener, useState } from "@odoo/owl";
import { signalScan, unlockAudio } from "@om_stock_barcode/app/feedback";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useBus, useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_service";

const MODEL = "om.stock.barcode";

const CODE_ICONS = {
    incoming: "arrow_downward",
    outgoing: "local_shipping",
    internal: "swap_horiz",
};

/**
 * The Warehouse Desk: a product grid with the stock of one location and a quick transfer beside it, the ready
 * transfers to validate together, and what was done today. The server methods are those of the Barcode app.
 */
export class StockDesk extends Component {
    static template = "om_stock_desk.Desk";
    static props = { ...standardActionServiceProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.barcode = useService("barcode");
        this.icons = CODE_ICONS;
        this.labels = {
            from: _t("From"),
            to: _t("To"),
            contact: _t("Contact"),
            chooseLocation: _t("Choose a location"),
            none: _t("None"),
        };
        this.nextKey = 1;
        this.timers = {};
        this.state = useState({
            tab: "products",
            busy: 0,
            feedback: null,
            operations: [],
            categories: [],
            settings: {},
            // grid
            products: [],
            more: false,
            search: "",
            categoryId: 0,
            inStock: false,
            figures: {},
            details: null,
            // quick transfer
            operationId: 0,
            source: false,
            dest: false,
            partner: false,
            picker: null,
            cart: [],
            missing: null,
            // receipts and deliveries: the open transfer of the order, or none on purpose
            order: null,
            noOrder: false,
            askNoOrder: false,
            orders: [],
            orderSearch: "",
            question: null,
            shortage: "ask",
            accepted: {},
            extraOk: false,
            // ready transfers
            ready: [],
            readyType: 0,
            readySearch: "",
            selected: {},
            results: {},
            progress: null,
            // today
            today: null,
            mine: false,
        });
        this.queue = Promise.resolve();
        useBus(this.barcode.bus, "barcode_scanned", (ev) => this.scan(ev.detail.barcode));
        useExternalListener(window, "keydown", (ev) => this.keepTyping(ev), { capture: true });
        onWillStart(() => this.start());
        onWillUnmount(() => Object.values(this.timers).forEach((timer) => clearTimeout(timer)));
    }

    async start() {
        const data = await this.call("desk_open");
        Object.assign(this.state, data);
        const first = data.operations.find((op) => op.code === "internal") || data.operations[0];
        if (first) {
            this.setOperation(first);
        }
        await Promise.all([this.loadProducts(), this.loadOrders()]);
    }

    // ------------------------------------------------------------------
    // Helpers
    // ------------------------------------------------------------------

    async call(method, args = []) {
        this.state.busy++;
        try {
            return await this.orm.call(MODEL, method, args);
        } finally {
            this.state.busy--;
        }
    }

    /** Only the answer to the last question of a kind counts: an earlier one can arrive later. */
    async callLast(kind, method, args) {
        this.last ??= {};
        const ticket = (this.last[kind] = (this.last[kind] || 0) + 1);
        const result = await this.call(method, args);
        return this.last[kind] === ticket ? result : null;
    }

    later(kind, callback) {
        clearTimeout(this.timers[kind]);
        this.timers[kind] = setTimeout(callback, 300);
    }

    fmt(value) {
        return String(Math.round(Number(value || 0) * 1000) / 1000);
    }

    time(value) {
        return value ? value.slice(11, 16) : "";
    }

    /** Typing goes to the search box of what was just opened: keys typed elsewhere are read as a scan. */
    focusSoon(selector) {
        requestAnimationFrame(() => requestAnimationFrame(() => document.querySelector(`.o_om_desk ${selector}`)?.focus()));
    }

    date(value) {
        return value ? value.slice(0, 10) : "";
    }

    show(feedback) {
        this.state.feedback = feedback;
        if (feedback) {
            signalScan(feedback.sound || feedback.type, this.state.settings.sound !== false);
        }
    }

    get operation() {
        return this.state.operations.find((op) => op.id === this.state.operationId);
    }

    get operationCode() {
        return this.operation?.code;
    }

    /** The place whose stock is on the cards: where the goods are taken, or where a receipt puts them. */
    get stockLocation() {
        return this.operationCode === "incoming" ? this.state.dest : this.state.source;
    }

    async openTab(tab) {
        this.state.tab = tab;
        this.state.feedback = null;
        this.state.details = null;
        this.state.picker = null;
        if (tab === "ready") {
            await this.loadReady();
        } else if (tab === "today") {
            await this.loadToday();
        } else {
            await this.refreshFigures();
        }
    }

    openPicking(id) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "stock.picking",
            res_id: id,
            views: [[false, "form"]],
        });
    }

    async printLabels(kind, id) {
        return this.action.doAction(await this.call("get_label_action", [kind, id]));
    }

    // ------------------------------------------------------------------
    // Product grid
    // ------------------------------------------------------------------

    async loadProducts(more = false) {
        const result = await this.callLast("products", "desk_products", [
            this.state.search.trim(),
            this.state.categoryId || false,
            this.stockLocation?.id || false,
            this.state.inStock,
            more ? this.state.products.length : 0,
        ]);
        if (!result) {
            return;
        }
        this.keepFigures(result.products);
        this.state.products = more ? [...this.state.products, ...result.products] : result.products;
        this.state.more = result.more;
    }

    keepFigures(products) {
        for (const product of products) {
            const { storable, on_hand, reserved, free } = product;
            this.state.figures[product.id] = { storable, on_hand, reserved, free };
        }
    }

    async refreshFigures() {
        const ids = new Set([...this.state.products, ...this.state.cart.map((line) => line.product)].map((p) => p.id));
        if (!ids.size) {
            return;
        }
        const figures = await this.callLast("figures", "desk_refresh", [[...ids], this.stockLocation?.id || false]);
        if (figures) {
            Object.assign(this.state.figures, figures);
        }
    }

    onSearch(ev) {
        this.state.search = ev.target.value;
        this.later("search", () => this.loadProducts());
    }

    /** Enter: a barcode typed or scanned in the search box goes to the transfer. */
    async onSearchKeydown(ev) {
        if (ev.key !== "Enter") {
            return;
        }
        ev.preventDefault();
        clearTimeout(this.timers.search);
        const value = this.state.search.trim();
        if (!value) {
            return this.loadProducts();
        }
        const result = await this.call("desk_scan", [value, this.stockLocation?.id || false]);
        if (result.type) {
            return this.loadProducts();
        }
        this.state.search = "";
        await this.applyScan(result);
        await this.loadProducts();
    }

    onCategory(ev) {
        this.state.categoryId = Number(ev.target.value);
        return this.loadProducts();
    }

    toggleInStock() {
        this.state.inStock = !this.state.inStock;
        return this.loadProducts();
    }

    freeClass(product) {
        const figures = this.state.figures[product.id];
        if (!figures?.storable) {
            return "";
        }
        return figures.free > 0 ? "o_om_desk_free_ok" : "o_om_desk_free_none";
    }

    cartQty(product) {
        return this.state.cart
            .filter((line) => line.product.id === product.id)
            .reduce((total, line) => total + Number(line.qty || 0), 0);
    }

    async showDetails(product) {
        this.state.details = await this.call("desk_stock", [product.id]);
    }

    // ------------------------------------------------------------------
    // Quick transfer
    // ------------------------------------------------------------------

    setOperation(operation) {
        this.state.operationId = operation.id;
        this.state.source = operation.source;
        this.state.dest = operation.dest;
        if (operation.code === "internal") {
            this.state.partner = false;
            if (operation.source && operation.source.id === operation.dest?.id) {
                this.state.dest = false;
            }
        }
        this.state.missing = null;
        this.state.picker = null;
        this.state.order = null;
        this.state.noOrder = false;
        this.state.askNoOrder = false;
        this.state.orders = [];
        this.state.orderSearch = "";
        this.listChanged();
    }

    async changeOperation(operation) {
        this.setOperation(operation);
        if (this.needsOrder) {
            this.focusSoon(".o_om_desk_order_search");
        }
        await Promise.all([this.stockLocationChanged(), this.loadOrders()]);
    }

    // ------------------------------------------------------------------
    // The order of a receipt or a delivery
    // ------------------------------------------------------------------

    /** Receipts and deliveries are made on the transfer of their order; without one only when chosen. */
    get needsOrder() {
        return ["incoming", "outgoing"].includes(this.operationCode) && !this.state.order && !this.state.noOrder;
    }

    async loadOrders() {
        if (!this.needsOrder) {
            return;
        }
        const rows = await this.callLast("orders", "desk_orders", [this.state.operationId, this.state.orderSearch.trim()]);
        if (rows) {
            this.state.orders = rows;
        }
    }

    onOrderSearch(ev) {
        this.state.orderSearch = ev.target.value;
        this.later("orders", () => this.loadOrders());
    }

    /** Enter: a transfer or an order number typed or scanned in the search box picks it. */
    async onOrderSearchKeydown(ev) {
        if (ev.key !== "Enter") {
            return;
        }
        ev.preventDefault();
        clearTimeout(this.timers.orders);
        await this.loadOrders();
        if (this.state.orders.length === 1 && !this.state.orders[0].started) {
            await this.chooseOrder(this.state.orders[0].id);
        }
    }

    async chooseOrder(pickingId) {
        const order = await this.call("desk_order", [pickingId]);
        if (order.type) {
            return this.show(order);
        }
        const operation = this.state.operations.find((op) => op.id === order.picking_type_id);
        if (!operation) {
            return this.show({ type: "error", message: _t("This operation cannot be used here.") });
        }
        if (operation.id !== this.state.operationId) {
            this.setOperation(operation);
        }
        this.state.feedback = null;
        this.state.order = order;
        this.state.source = order.source;
        this.state.dest = order.dest;
        this.state.partner = order.partner;
        this.keepFigures(order.lines.map((line) => line.product));
        this.listChanged();
        await this.stockLocationChanged();
    }

    /** Back to the list of the orders; the products already in the list stay. */
    async changeOrder() {
        const operation = this.operation;
        const cart = this.state.cart;
        this.setOperation(operation);
        this.state.cart = cart;
        this.state.accepted = {};
        this.focusSoon(".o_om_desk_order_search");
        await Promise.all([this.stockLocationChanged(), this.loadOrders()]);
    }

    withoutOrder() {
        this.state.askNoOrder = false;
        this.state.noOrder = true;
    }

    expected(product) {
        const line = this.state.order?.lines.find((row) => row.product.id === product.id);
        return line ? line.expected : null;
    }

    orderLineClass(line) {
        const qty = this.cartQty(line.product);
        if (!qty) {
            return "";
        }
        return qty > line.expected ? "o_om_desk_order_over" : qty === line.expected ? "o_om_desk_order_full" : "o_om_desk_order_part";
    }

    /** The products the order does not expect, or more than it expects. */
    get overProducts() {
        const products = new Map(this.state.cart.map((line) => [line.product.id, line.product]));
        return [...products.values()].filter((product) => this.cartQty(product) > (this.expected(product) ?? 0));
    }

    /** Asked before a scan adds what the order does not expect: the scan is cancelled with No. */
    async confirmExtra(product, qty) {
        const expected = this.expected(product);
        const total = this.cartQty(product) + qty;
        if ((expected !== null && total <= expected) || total <= (this.state.accepted[product.id] || 0)) {
            return true;
        }
        signalScan("ask", this.state.settings.sound !== false);
        const order = this.state.order.origin || this.state.order.name;
        const ok = await new Promise((resolve) => {
            this.dialog.add(
                ConfirmationDialog,
                {
                    title: expected === null ? _t("Not on the order") : _t("More than ordered"),
                    body:
                        expected === null
                            ? _t("%(product)s is not on %(order)s. Add it anyway?", { product: product.name, order })
                            : _t("%(order)s expects %(expected)s %(uom)s of %(product)s. Add more anyway?", {
                                  order,
                                  expected: this.fmt(expected),
                                  uom: product.uom,
                                  product: product.name,
                              }),
                    confirmLabel: _t("Add it"),
                    confirm: () => resolve(true),
                    cancelLabel: _t("Cancel the scan"),
                    cancel: () => resolve(false),
                },
                { onClose: () => resolve(false) }
            );
        });
        if (ok) {
            this.state.accepted[product.id] = total;
        }
        return ok;
    }

    /** 'add' once every product the order does not expect was accepted. */
    get extraAnswer() {
        const over = this.overProducts;
        if (over.some((product) => this.cartQty(product) > (this.state.accepted[product.id] || 0))) {
            return this.state.extraOk ? "add" : "ask";
        }
        return over.length || this.state.extraOk ? "add" : "ask";
    }

    acceptExtra() {
        for (const product of this.overProducts) {
            this.state.accepted[product.id] = this.cartQty(product);
        }
        this.state.extraOk = true;
        return this.transfer(this.state.shortage);
    }

    /** The questions asked about a list do not hold for another one. */
    listChanged() {
        this.state.missing = null;
        this.state.question = null;
        this.state.shortage = "ask";
        this.state.extraOk = false;
    }

    /** Figures and lots belong to a place. */
    async stockLocationChanged() {
        await Promise.all([
            this.refreshFigures(),
            this.state.inStock ? this.loadProducts() : null,
            ...this.state.cart.map((line) => this.loadLots(line)),
        ]);
    }

    async openPicker(kind) {
        if (this.state.picker?.kind === kind) {
            this.state.picker = null;
            return;
        }
        this.state.picker = { kind, search: "", rows: [] };
        this.focusSoon(".o_om_desk_picker input");
        await this.searchPicker("");
    }

    /** A key typed while a list of places or contacts is open goes into its search box, never to the scanner. */
    keepTyping(ev) {
        if (
            !this.state.picker ||
            ev.key?.length !== 1 ||
            ev.ctrlKey ||
            ev.metaKey ||
            ev.altKey ||
            ev.target.matches?.("input, textarea, select, [contenteditable='true']")
        ) {
            return;
        }
        ev.preventDefault();
        ev.stopPropagation();
        const picker = this.state.picker;
        picker.search += ev.key;
        this.focusSoon(".o_om_desk_picker input");
        this.later("picker", () => this.searchPicker(picker.search));
    }

    /** Enter: the only row found is chosen, as a scanner does. */
    async onPickerKeydown(ev) {
        if (ev.key !== "Enter" || !this.state.picker) {
            return;
        }
        ev.preventDefault();
        clearTimeout(this.timers.picker);
        await this.searchPicker(ev.target.value);
        if (this.state.picker?.rows.length === 1) {
            await this.pick(this.state.picker.rows[0]);
        }
    }

    onPickerSearch(ev) {
        const value = ev.target.value;
        this.state.picker.search = value;
        this.later("picker", () => this.searchPicker(value));
    }

    async searchPicker(search) {
        const method = this.state.picker.kind === "partner" ? "desk_partners" : "desk_locations";
        const rows = await this.callLast("picker", method, [search]);
        if (rows && this.state.picker) {
            this.state.picker.rows = rows;
        }
    }

    async pick(row) {
        const kind = this.state.picker.kind;
        this.state.picker = null;
        await this.setPlace(kind, row);
    }

    async setPlace(kind, row) {
        const before = this.stockLocation?.id;
        this.state[kind] = row;
        this.state.missing = null;
        if (this.stockLocation?.id !== before) {
            await this.stockLocationChanged();
        }
    }

    get lotsWanted() {
        return Boolean(this.operation?.lots);
    }

    /** Goods that come from outside have no lot in stock yet: its name is typed. */
    get lotsTyped() {
        return this.operationCode === "incoming";
    }

    isTracked(line) {
        return this.lotsWanted && line.product.tracking !== "none";
    }

    async loadLots(line) {
        if (!this.isTracked(line) || this.lotsTyped) {
            line.lots = [];
            return;
        }
        line.lots = await this.call("desk_lots", [line.product.id, this.stockLocation?.id || false]);
        if (line.lot && !line.lots.some((lot) => lot.name === line.lot)) {
            line.lots = [{ id: 0, name: line.lot, free: 0, expiry: "" }, ...line.lots];
        }
    }

    async addProduct(product, qty = 1, lot = "") {
        if (this.needsOrder) {
            return this.show({ type: "warning", message: _t("Choose the order first, or Without an order.") });
        }
        const same = this.state.cart.filter((line) => line.product.id === product.id);
        const lotOnly = product.tracking === "serial" && this.lotsWanted && lot && same.some((line) => !line.lot);
        if (this.state.order && !lotOnly && !(await this.confirmExtra(product, product.tracking === "serial" && this.lotsWanted ? 1 : qty))) {
            return this.show({ type: "warning", message: _t("%s is not added.", product.name) });
        }
        this.keepFigures([product]);
        this.listChanged();
        this.state.feedback = null;
        if (product.tracking === "serial" && this.lotsWanted) {
            if (lot && same.some((line) => line.lot === lot)) {
                return this.show({ type: "error", message: _t("Serial number %s is already in the list.", lot) });
            }
            const empty = lot && same.find((line) => !line.lot);
            if (empty) {
                empty.lot = lot;
                return this.loadLots(empty);
            }
            qty = 1;
        } else {
            const line = lot
                ? same.find((other) => other.lot === lot) || same.find((other) => !other.lot)
                : same[same.length - 1];
            if (line) {
                if (lot && !line.lot) {
                    line.lot = lot;
                } else {
                    line.qty = this.fmt(Number(line.qty || 0) + qty);
                }
                return;
            }
        }
        this.state.cart.push({ key: this.nextKey++, product, qty: this.fmt(qty), lot, lots: [] });
        await this.loadLots(this.state.cart[this.state.cart.length - 1]);
    }

    /** Another line of the same product, for a second lot. */
    async splitLine(line) {
        const index = this.state.cart.indexOf(line);
        const copy = { key: this.nextKey++, product: line.product, qty: "1", lot: "", lots: [] };
        this.state.cart.splice(index + 1, 0, copy);
        await this.loadLots(this.state.cart[index + 1]);
    }

    onQty(line, ev) {
        line.qty = ev.target.value;
        this.listChanged();
    }

    changeQty(line, delta) {
        const qty = Number(line.qty || 0) + delta;
        this.listChanged();
        if (qty <= 0) {
            return this.removeLine(line);
        }
        line.qty = this.fmt(qty);
    }

    onLot(line, ev) {
        line.lot = ev.target.value;
        this.listChanged();
    }

    removeLine(line) {
        this.state.cart = this.state.cart.filter((other) => other.key !== line.key);
        this.listChanged();
    }

    clearCart() {
        this.state.cart = [];
        this.state.accepted = {};
        this.listChanged();
    }

    /** Told while the list is made; the server checks it again when the transfer is validated. */
    isShort(line) {
        const figures = this.state.figures[line.product.id];
        return (
            this.operationCode !== "incoming" &&
            this.stockLocation?.internal &&
            figures?.storable &&
            this.cartQty(line.product) > figures.free
        );
    }

    shortText(line) {
        return _t("Only %s free here", this.fmt(Math.max(this.state.figures[line.product.id].free, 0)));
    }

    get canTransfer() {
        return (
            !this.state.busy && this.state.cart.length && this.state.source && this.state.dest && !this.needsOrder
        );
    }

    get cartTotal() {
        return this.fmt(this.state.cart.reduce((total, line) => total + Number(line.qty || 0), 0));
    }

    async transfer(shortage = "ask", backorder = "ask") {
        if (!this.canTransfer) {
            return;
        }
        this.state.shortage = shortage;
        const result = await this.call("desk_transfer", [
            {
                picking_id: this.state.order ? this.state.order.id : false,
                picking_type_id: this.state.operationId,
                location_id: this.state.source.id,
                location_dest_id: this.state.dest.id,
                partner_id: this.state.partner ? this.state.partner.id : false,
                lines: this.state.cart.map((line) => ({
                    product_id: line.product.id,
                    qty: Number(line.qty || 0),
                    lot_name: line.lot,
                })),
            },
            shortage,
            this.extraAnswer,
            backorder,
        ]);
        this.state.missing = result.missing || null;
        this.state.question = result.extra
            ? { kind: "extra", rows: result.extra }
            : result.backorder
              ? { kind: "backorder", rows: result.backorder }
              : null;
        if (result.missing || this.state.question) {
            return signalScan("ask", this.state.settings.sound !== false);
        }
        if (!result.picking_id) {
            return this.show(result);
        }
        // The transfer exists from here on, also while a window of Inventory waits for an answer.
        this.clearCart();
        this.state.partner = false;
        if (this.state.order) {
            // The next one: back to the list of the orders, the done one is gone from it.
            this.setOperation(this.operation);
            this.loadOrders();
        }
        this.show(result);
        if (result.action) {
            await this.action.doAction(result.action, {
                onClose: async () => {
                    if (!result.done) {
                        this.show(await this.call("desk_result", [result.picking_id]));
                        await this.refreshFigures();
                    }
                },
            });
        }
        await this.refreshFigures();
    }

    // ------------------------------------------------------------------
    // Scans
    // ------------------------------------------------------------------

    scan(barcode) {
        barcode = (barcode || "").trim();
        if (!barcode || document.querySelector(".modal .o_dialog, .o_dialog .modal")) {
            return this.queue;
        }
        unlockAudio();
        this.queue = this.queue
            .then(async () => {
                const result = await this.call("desk_scan", [barcode, this.stockLocation?.id || false]);
                return result.type ? this.show(result) : this.applyScan(result);
            })
            .catch((error) => this.show({ type: "error", message: error?.data?.message || String(error) }));
        return this.queue;
    }

    async applyScan(result) {
        const ordersHere = this.state.tab === "products" && ["incoming", "outgoing"].includes(this.operationCode);
        if (result.kind === "origin" && ordersHere && !this.state.order) {
            this.state.noOrder = false;
            this.state.orderSearch = result.origin;
            await this.loadOrders();
            return signalScan("location", this.state.settings.sound !== false);
        }
        if (
            result.kind === "picking" &&
            result.open &&
            this.state.tab === "products" &&
            ["incoming", "outgoing"].includes(result.code)
        ) {
            await this.chooseOrder(result.id);
            if (this.state.order) {
                signalScan("location", this.state.settings.sound !== false);
            }
            return;
        }
        if (result.kind === "picking" || result.kind === "origin") {
            this.state.readyType = 0;
            this.state.readySearch = result.name || result.origin;
            await this.openTab("ready");
            return signalScan("location", this.state.settings.sound !== false);
        }
        if (this.state.tab !== "products") {
            await this.openTab("products");
        }
        if (result.kind === "operation") {
            const operation = this.state.operations.find((op) => op.id === result.id);
            if (!operation) {
                return this.show({ type: "error", message: _t("This operation cannot be used here.") });
            }
            await this.changeOperation(operation);
        } else if (result.kind === "location") {
            // Before the products it is where they are, after them it is where they go.
            const kind =
                this.operationCode === "incoming" || (this.operationCode === "internal" && this.state.cart.length)
                    ? "dest"
                    : "source";
            await this.setPlace(kind, result.location);
        } else {
            await this.addProduct(result.product, result.qty, result.lot_name);
            if (this.state.feedback) {
                return;
            }
            return signalScan("success", this.state.settings.sound !== false);
        }
        signalScan("location", this.state.settings.sound !== false);
    }

    // ------------------------------------------------------------------
    // Ready transfers
    // ------------------------------------------------------------------

    async loadReady() {
        const rows = await this.callLast("ready", "desk_ready", [this.state.readyType || false, this.state.readySearch]);
        if (!rows) {
            return;
        }
        this.state.ready = rows;
        const ids = new Set(rows.map((row) => row.id));
        for (const id of Object.keys(this.state.selected)) {
            if (!ids.has(Number(id))) {
                delete this.state.selected[id];
            }
        }
    }

    onReadyType(ev) {
        this.state.readyType = Number(ev.target.value);
        return this.loadReady();
    }

    onReadySearch(ev) {
        this.state.readySearch = ev.target.value;
        this.later("ready", () => this.loadReady());
    }

    /** What can be validated without a question: complete, and not being picked by somebody. */
    canSelect(row) {
        return !row.started && !row.short && this.state.results[row.id]?.result !== "done";
    }

    get selectable() {
        return this.state.ready.filter((row) => this.canSelect(row));
    }

    get selectedRows() {
        return this.state.ready.filter((row) => this.state.selected[row.id] && this.canSelect(row));
    }

    get allSelected() {
        return this.selectable.length > 0 && this.selectedRows.length === this.selectable.length;
    }

    toggleRow(row) {
        if (this.state.selected[row.id]) {
            delete this.state.selected[row.id];
        } else {
            this.state.selected[row.id] = true;
        }
    }

    toggleAll() {
        const all = this.allSelected;
        for (const row of this.selectable) {
            if (all) {
                delete this.state.selected[row.id];
            } else {
                this.state.selected[row.id] = true;
            }
        }
    }

    /** One request each: every transfer is saved on its own, one that fails does not stop the others. */
    async validateSelected() {
        const rows = this.selectedRows;
        if (!rows.length || this.state.progress) {
            return;
        }
        this.state.feedback = null;
        this.state.progress = { done: 0, total: rows.length };
        let validated = 0;
        try {
            for (const row of rows) {
                let result;
                try {
                    result = await this.call("desk_validate", [row.id]);
                } catch (error) {
                    result = { result: "error", message: error?.data?.message || String(error) };
                }
                this.state.results[row.id] = { result: result.result, message: result.message };
                delete this.state.selected[row.id];
                this.state.progress.done++;
                if (result.result === "done") {
                    validated++;
                    if (result.action) {
                        await this.action.doAction(result.action);
                    }
                }
            }
        } finally {
            this.state.progress = null;
        }
        const left = rows.length - validated;
        this.show(
            left
                ? {
                      type: "warning",
                      message: _t("%(done)s transfer(s) done, %(left)s left to look at.", { done: validated, left }),
                  }
                : { type: "success", sound: "done", message: _t("%s transfer(s) done.", validated) }
        );
    }

    reloadReady() {
        this.state.results = {};
        this.state.feedback = null;
        return this.loadReady();
    }

    // ------------------------------------------------------------------
    // Today
    // ------------------------------------------------------------------

    async loadToday() {
        const today = await this.callLast("today", "desk_today", [this.state.mine]);
        if (today) {
            this.state.today = today;
        }
    }

    toggleMine() {
        this.state.mine = !this.state.mine;
        return this.loadToday();
    }

    get todayTotals() {
        const totals = Object.fromEntries(this.state.today.totals.map((row) => [row.code, row.count]));
        return [
            { code: "incoming", name: _t("Receipts"), icon: CODE_ICONS.incoming, count: totals.incoming || 0 },
            { code: "internal", name: _t("Internal Transfers"), icon: CODE_ICONS.internal, count: totals.internal || 0 },
            { code: "outgoing", name: _t("Deliveries"), icon: CODE_ICONS.outgoing, count: totals.outgoing || 0 },
            { code: "count", name: _t("Stock Adjustments"), icon: "checklist", count: this.state.today.counts.length },
        ];
    }
}

registry.category("actions").add("om_stock_desk.desk", StockDesk);
