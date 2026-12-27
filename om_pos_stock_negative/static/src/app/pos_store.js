/* global Sha1 */

import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { formatFloat } from "@web/core/utils/numbers";
import { PosStore } from "@point_of_sale/app/services/pos_store";
import { makeAwaitable } from "@point_of_sale/app/utils/make_awaitable_dialog";
import { NumberPopup } from "@point_of_sale/app/components/popups/number_popup/number_popup";
import { OmStockDialog } from "@om_pos_stock_negative/app/stock_dialog/stock_dialog";

const REFRESH_TIMEOUT = 4000;

patch(PosStore.prototype, {
    async setup() {
        // Stock and policy of the products, by id: never saved, always from the server.
        this.omStock = { products: {}, kits: {}, location: "", canOverride: false, upToDate: false };
        this.omCheckingOrder = false;
        // Lines added by a product barcode, and the line whose product is on the scale.
        this.omScannedValues = new WeakSet();
        this.omWeighing = null;
        const handleConfigurableProduct = this.handleConfigurableProduct;
        this.handleConfigurableProduct = (values, productTemplate, opts, ...args) => {
            if (opts?.code && opts.code.type !== "weight") {
                this.omScannedValues.add(values);
            }
            return handleConfigurableProduct(values, productTemplate, opts, ...args);
        };
        await super.setup(...arguments);
    },

    async afterProcessServerData() {
        const result = await super.afterProcessServerData(...arguments);
        this.omRefreshStock();
        return result;
    },

    async posBackOnline() {
        const result = await super.posBackOnline(...arguments);
        this.omRefreshStock();
        return result;
    },

    async loadNewProducts() {
        const result = await super.loadNewProducts(...arguments);
        const unknown = this.omGetStockableProductIds().filter(
            (id) => !(id in this.omStock.products) && !(id in this.omStock.kits)
        );
        if (unknown.length) {
            this.omRefreshStock(unknown);
        }
        return result;
    },

    async postSyncAllOrders(orders) {
        const result = await super.postSyncAllOrders(...arguments);
        const products = new Set();
        for (const order of orders) {
            if (order.finalized) {
                order.lines.forEach((line) => line.product_id && products.add(line.product_id.id));
            }
        }
        if (products.size) {
            this.omRefreshStock([...products]);
        }
        return result;
    },

    // ------------------------------------------------------------------
    // Stock
    // ------------------------------------------------------------------

    omGetStockableProductIds() {
        return this.models["product.product"]
            .filter((product) => product.product_tmpl_id?.type === "consu")
            .map((product) => product.id);
    },

    /**
     * @returns {Promise<boolean>} whether the server answered
     */
    async omRefreshStock(productIds = this.omGetStockableProductIds()) {
        if (this.config.om_negative_policy === "allow" && !this.config.om_negative_show_stock) {
            return true;
        }
        let timeout;
        try {
            if (this.data.network.offline) {
                throw new Error("offline");
            }
            const answer = this.data.call("pos.config", "om_negative_get_stock", [
                [this.config.id],
                productIds,
            ]);
            const result = await Promise.race([
                answer,
                new Promise((resolve, reject) => {
                    timeout = setTimeout(() => reject(new Error("timeout")), REFRESH_TIMEOUT);
                }),
            ]);
            const products = { ...this.omStock.products };
            const kits = { ...this.omStock.kits };
            for (const id of productIds) {
                delete products[id];
                delete kits[id];
            }
            this.omStock = {
                products: Object.assign(products, result.products),
                kits: Object.assign(kits, result.kits),
                location: result.location || "",
                canOverride: result.can_override,
                upToDate: true,
            };
            return true;
        } catch (error) {
            // A sale never depends on this answer.
            console.warn("The stock of the products could not be read", error);
            this.omStock.upToDate = false;
            return false;
        } finally {
            clearTimeout(timeout);
        }
    },

    omFormatQuantity(quantity) {
        const unit = this.models["decimal.precision"].find((dp) => dp.name === "Product Unit");
        return formatFloat(quantity, { digits: [69, unit.digits], trailingZeros: false });
    },

    /**
     * Stock of a product or of all the variants of a product template. For a kit, how many the stock of its
     * components makes.
     */
    omGetProductStock(product) {
        const variants = product.product_variant_ids || [product];
        let quantity = null;
        for (const variant of variants) {
            const data = this.omStock.products[variant.id];
            const components = this.omStock.kits[variant.id];
            if (data) {
                quantity = (quantity || 0) + data.quantity;
            } else if (components?.length) {
                const kits = components.map(([id, perKit]) =>
                    perKit ? this.omStock.products[id].quantity / perKit : Infinity
                );
                quantity = (quantity || 0) + Math.floor(Math.min(...kits) + 1e-6);
            }
        }
        return quantity;
    },

    // ------------------------------------------------------------------
    // Quantities taken by the orders
    // ------------------------------------------------------------------

    omAddNeed(needs, product, quantity) {
        for (const [id, perKit] of this.omStock.kits[product.id] || [[product.id, 1]]) {
            needs[id] = (needs[id] || 0) + quantity * perKit;
        }
    },

    omGetOrderNeeds(order, needs = {}) {
        // Products delivered later leave from the warehouse, not from this screen.
        if (order.shipping_date) {
            return needs;
        }
        for (const line of order.lines) {
            const quantity = line.getQuantity();
            // The stock of a settled sales order is reserved or delivered by that order.
            if (
                quantity > 0 &&
                line.product_id &&
                !line.refunded_orderline_id &&
                !line.sale_order_line_id
            ) {
                this.omAddNeed(needs, line.product_id, quantity);
            }
        }
        return needs;
    },

    omGetOtherNeeds(order) {
        const needs = {};
        for (const other of this.models["pos.order"].getAll()) {
            if (
                other.uuid !== order.uuid &&
                other.state !== "cancel" &&
                (!other.finalized || other.isUnsyncedPaid)
            ) {
                this.omGetOrderNeeds(other, needs);
            }
        }
        return needs;
    },

    /**
     * @param {Object} order
     * @param {Object} [added] quantities about to be added, by product id
     * @returns {Array} what is missing, for the products added or for the whole order
     */
    omGetShortages(order, added = null) {
        const needs = this.omGetOrderNeeds(order);
        for (const id in added || {}) {
            needs[id] = (needs[id] || 0) + added[id];
        }
        const others = this.omGetOtherNeeds(order);
        const unit = this.models["decimal.precision"].find((dp) => dp.name === "Product Unit");
        const accepted = order.uiState.omNegativeAccepted || {};
        const shortages = [];
        for (const id in added || needs) {
            const data = this.omStock.products[id];
            if (!data || data.policy === "allow" || !needs[id]) {
                continue;
            }
            const missing = needs[id] + (others[id] || 0) - data.quantity;
            if (unit.round(missing - data.tolerance) <= 0 || needs[id] <= (accepted[id] || 0)) {
                continue;
            }
            shortages.push({
                id,
                name: data.name,
                unit: data.unit,
                policy: data.policy,
                onHand: data.quantity,
                others: others[id] || 0,
                needed: needs[id],
                missing: Math.min(needs[id], missing),
            });
        }
        return shortages;
    },

    // ------------------------------------------------------------------
    // Checks
    // ------------------------------------------------------------------

    omNotify(message) {
        this.omCloseNotification?.();
        this.omCloseNotification = this.notification.add(message, { type: "warning" });
    },

    omNotifyNotChecked() {
        this.omNotify(_t("The stock could not be checked: the server cannot be reached."));
    },

    omAccept(order, shortages) {
        const accepted = { ...(order.uiState.omNegativeAccepted || {}) };
        shortages.forEach((shortage) => (accepted[shortage.id] = shortage.needed));
        order.uiState.omNegativeAccepted = accepted;
    },

    /**
     * Show what is blocked: the sale goes on when a manager overrides it.
     *
     * @returns {Promise<boolean>} whether the sale goes on
     */
    async omAskShortages(order, shortages) {
        const answer = await makeAwaitable(this.dialog, OmStockDialog, {
            shortages,
            canOverride: Boolean(this.config.module_pos_hr || this.omStock.canOverride),
            location: this.omStock.location,
            formatQuantity: (quantity) => this.omFormatQuantity(quantity),
        });
        if (!answer) {
            return false;
        }
        const manager = await this.omGetManagerName();
        if (!manager) {
            return false;
        }
        order.om_negative_override = manager;
        this.omAccept(order, shortages);
        return true;
    },

    /**
     * The manager who overrides a block: the cashier when he is a manager, else the employee of the PIN.
     * Without employees, the user needs the right to override negative stock.
     */
    async omGetManagerName() {
        if (!this.config.module_pos_hr) {
            return this.omStock.canOverride && this.user.name;
        }
        const cashier = this.getCashier();
        if (cashier?._role === "manager") {
            return cashier.name;
        }
        const pin = await makeAwaitable(this.dialog, NumberPopup, {
            title: _t("Manager PIN"),
            formatDisplayedValue: (value) => value.replace(/./g, "•"),
        });
        if (!pin) {
            return false;
        }
        const manager = this.models["hr.employee"].find(
            (employee) => employee._role === "manager" && employee._pin === Sha1.hash(pin)
        );
        if (!manager) {
            this.notification.add(_t("No manager has this PIN."), { type: "danger" });
            return false;
        }
        return manager.name;
    },

    /**
     * A block asks, a warning only shows a message.
     *
     * @returns {Promise<boolean>} whether the sale goes on
     */
    async omHandleShortages(order, shortages) {
        if (!shortages.length) {
            return true;
        }
        if (this.data.network.offline || !this.omStock.upToDate) {
            this.omNotifyNotChecked();
            return true;
        }
        const blocked = shortages.filter((shortage) => shortage.policy === "block");
        if (blocked.length) {
            return await this.omAskShortages(order, blocked);
        }
        this.omNotify(
            _t("Not enough stock: %s", shortages.map((s) => this.omDescribe(s)).join(", "))
        );
        return true;
    },

    omDescribe(shortage) {
        return _t("%(product)s (missing %(quantity)s %(unit)s)", {
            product: shortage.name,
            quantity: this.omFormatQuantity(shortage.missing),
            unit: shortage.unit,
        });
    },

    /**
     * A line is about to be added.
     *
     * @returns {Promise<boolean>} whether it may be added
     */
    async omCheckAddedLine(order, values, quantity) {
        const added = {};
        if (
            quantity > 0 &&
            !order.shipping_date &&
            !values.refunded_orderline_id &&
            !values.sale_order_line_id
        ) {
            if (values.combo_line_ids?.length) {
                for (const command of values.combo_line_ids) {
                    const line = Array.isArray(command) ? command[1] : command;
                    this.omAddNeed(added, line.product_id, line.qty);
                }
            } else {
                this.omAddNeed(added, values.product_id, quantity);
            }
        }
        return await this.omHandleShortages(order, this.omGetShortages(order, added));
    },

    /**
     * The quantity of a line was raised: a block puts the former quantity back until a manager accepts it.
     */
    async omCheckQuantity(order, line, formerQuantity) {
        const products = {};
        for (const changed of [line, ...(line.combo_line_ids || [])]) {
            this.omAddNeed(products, changed.product_id, 0);
        }
        const quantity = line.getQuantity();
        const keepPrice = Boolean(line.combo_line_ids?.length);
        const shortages = this.omGetShortages(order, products);
        const blocked = shortages.filter((shortage) => shortage.policy === "block");
        if (blocked.length && !this.data.network.offline && this.omStock.upToDate) {
            line.setQuantity(formerQuantity, keepPrice);
            this.numberBuffer.reset();
        }
        const isAccepted = await this.omHandleShortages(order, shortages);
        if (isAccepted && order.lines.includes(line) && line.getQuantity() !== quantity) {
            line.setQuantity(quantity, keepPrice);
        }
    },

    /**
     * Last check, with the stock read again, before any payment is started.
     */
    async omCheckOrder(order) {
        if (this.omCheckingOrder) {
            return false;
        }
        const productIds = [
            ...new Set(
                order.lines
                    .filter((line) => line.product_id?.product_tmpl_id?.type === "consu")
                    .map((line) => line.product_id.id)
            ),
        ];
        if (!productIds.length || this.config.om_negative_policy === "allow") {
            return true;
        }
        this.omCheckingOrder = true;
        try {
            if (!(await this.omRefreshStock(productIds))) {
                this.omNotifyNotChecked();
                return true;
            }
            return await this.omHandleShortages(order, this.omGetShortages(order));
        } finally {
            this.omCheckingOrder = false;
        }
    },

    // ------------------------------------------------------------------
    // Screens
    // ------------------------------------------------------------------

    /**
     * The variant and the choices of a combo are known here, before the line is added. The quantity of a weighed
     * product is known later: see `weighProduct`.
     */
    async handleComboProduct(values, order, configure = true, { line } = {}) {
        const result = await super.handleComboProduct(...arguments);
        if (result === false || line) {
            return result;
        }
        const template = values.product_tmpl_id;
        const isWeighed =
            template.to_weight &&
            this.config.iface_electronic_scale &&
            template.isScaleAvailable &&
            (configure || this.omScannedValues.has(values));
        this.omWeighing = isWeighed ? { order, values } : null;
        if (!isWeighed && !(await this.omCheckAddedLine(order, values, values.qty))) {
            return false;
        }
        return result;
    },

    async weighProduct() {
        const adding = this.omWeighing;
        this.omWeighing = null;
        const weight = await super.weighProduct(...arguments);
        if (
            weight &&
            adding &&
            !(await this.omCheckAddedLine(adding.order, adding.values, weight))
        ) {
            return false;
        }
        return weight;
    },

    async pay() {
        const order = this.getOrder();
        if (order?.canPay() && !(await this.omCheckOrder(order))) {
            return;
        }
        return await super.pay(...arguments);
    },

    async validateOrderFast() {
        const order = this.getOrder();
        if (order?.canPay() && !(await this.omCheckOrder(order))) {
            return;
        }
        return await super.validateOrderFast(...arguments);
    },
});
