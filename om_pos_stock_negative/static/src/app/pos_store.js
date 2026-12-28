/* global Sha1 */

import { patch } from "@web/core/utils/patch";
import { _t } from "@web/core/l10n/translation";
import { formatFloat, roundDecimals } from "@web/core/utils/numbers";
import { PosStore } from "@point_of_sale/app/store/pos_store";
import { makeAwaitable } from "@point_of_sale/app/store/make_awaitable_dialog";
import { NumberPopup } from "@point_of_sale/app/utils/input_popups/number_popup";
import { OmStockDialog } from "@om_pos_stock_negative/app/stock_dialog/stock_dialog";

const REFRESH_TIMEOUT = 4000;

patch(PosStore.prototype, {
    async setup() {
        // Stock and policy of the products, by id: never saved, always from the server.
        this.omStock = { products: {}, kits: {}, location: "", canOverride: false, upToDate: false };
        this.omCheckingOrder = false;
        // The product being added, until its variant or its weight is known.
        this.omAdding = null;
        // Around all the other changes of this method: they expect a line once the product is accepted.
        const addLineToCurrentOrder = this.addLineToCurrentOrder;
        this.addLineToCurrentOrder = async function (vals, opts = {}, configure = true) {
            return await this.omAddLine(
                () => addLineToCurrentOrder.call(this, vals, opts, configure),
                vals,
                opts,
                configure
            );
        };
        await super.setup(...arguments);
        this.models["product.product"].addEventListener("create", ({ ids }) => {
            const unknown = this.omGetStockableProductIds(ids).filter(
                (id) => !(id in this.omStock.products) && !(id in this.omStock.kits)
            );
            if (unknown.length) {
                this.omRefreshStock(unknown);
            }
        });
        window.addEventListener("online", () => this.omRefreshStock());
    },

    async afterProcessServerData() {
        const result = await super.afterProcessServerData(...arguments);
        this.omRefreshStock();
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

    omGetStockableProductIds(ids = null) {
        const products = ids
            ? ids.map((id) => this.models["product.product"].get(id)).filter(Boolean)
            : this.models["product.product"].getAll();
        return products.filter((product) => product.type === "consu").map((product) => product.id);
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
        const unit = this.models["decimal.precision"].find((dp) => dp.name === "Product Unit of Measure");
        return formatFloat(quantity, { digits: [69, unit.digits], trailingZeros: false });
    },

    /**
     * Stock of a product, or of all its variants when the user chooses one. For a kit, how many the stock of its
     * components makes.
     */
    omGetProductStock(product) {
        const variants = product.isConfigurable()
            ? this.models["product.product"].filter(
                  (variant) => variant.raw.product_tmpl_id === product.raw.product_tmpl_id
              )
            : [product];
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
            const quantity = line.get_quantity();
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
        const unit = this.models["decimal.precision"].find((dp) => dp.name === "Product Unit of Measure");
        const accepted = order.uiState.omNegativeAccepted || {};
        const shortages = [];
        for (const id in added || needs) {
            const data = this.omStock.products[id];
            if (!data || data.policy === "allow" || !needs[id]) {
                continue;
            }
            const missing = needs[id] + (others[id] || 0) - data.quantity;
            if (roundDecimals(missing - data.tolerance, unit.digits) <= 0 || needs[id] <= (accepted[id] || 0)) {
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
        order.update({ om_negative_override: manager });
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
        const cashier = this.get_cashier();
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
     * Quantities are about to be added, by product id.
     *
     * @returns {Promise<boolean>} whether they may be added
     */
    async omCheckAdded(order, added) {
        return await this.omHandleShortages(order, this.omGetShortages(order, added));
    },

    async omCheckAddedProduct(order, product, quantity) {
        const added = {};
        if (quantity > 0 && !order.shipping_date) {
            this.omAddNeed(added, product, quantity);
        }
        return await this.omCheckAdded(order, added);
    },

    /**
     * The quantity the line will have, see `setOptions` of the order line.
     */
    omGetAddedQuantity(vals, code) {
        const packaging =
            code && this.models["product.packaging"].getAllBy("barcode")[code.code];
        if (packaging) {
            return packaging.qty;
        }
        return ["weight", "quantity", "discount"].includes(code?.type) ? code.value : vals.qty ?? 1;
    },

    /**
     * Check a product before its line is added. The variant, the choices of a combo and the weight are only known
     * once the user gave them: see `openConfigurator`, `weighProduct` and the popup of the combos.
     */
    async omAddLine(addLine, vals, opts, configure) {
        const product =
            typeof vals.product_id === "number"
                ? this.models["product.product"].get(vals.product_id)
                : vals.product_id;
        if (!product || vals.refunded_orderline_id || vals.sale_order_line_id) {
            return await addLine();
        }
        const order = this.get_order() || this.add_new_order();
        const isWeighed =
            configure &&
            product.to_weight &&
            this.config.iface_electronic_scale &&
            product.isScaleAvailable;
        const quantity = this.omGetAddedQuantity(vals, opts.code);
        const isAskedLater =
            configure && (isWeighed || product.isConfigurable() || product.isCombo());
        if (!isAskedLater) {
            return (await this.omCheckAddedProduct(order, product, quantity))
                ? await addLine()
                : undefined;
        }
        const adding = { order, product, quantity, isWeighed, isRefused: false };
        this.omAdding = adding;
        try {
            return await addLine();
        } catch (error) {
            // The loyalty programs read the line, also when none was added.
            if (!adding.isRefused) {
                throw error;
            }
        } finally {
            this.omAdding = null;
        }
    },

    omSetQuantity(line, quantity) {
        const comboLines = line.combo_line_ids || [];
        line.set_quantity(quantity, Boolean(comboLines.length));
        comboLines.forEach((comboLine) => comboLine.set_quantity(quantity, true));
    },

    /**
     * The quantity of a line was raised: a block puts the former quantity back until a manager accepts it.
     */
    async omCheckQuantity(order, line, formerQuantity) {
        const products = {};
        for (const changed of [line, ...(line.combo_line_ids || [])]) {
            this.omAddNeed(products, changed.product_id, 0);
        }
        const quantity = line.get_quantity();
        const shortages = this.omGetShortages(order, products);
        const blocked = shortages.filter((shortage) => shortage.policy === "block");
        if (blocked.length && !this.data.network.offline && this.omStock.upToDate) {
            this.omSetQuantity(line, formerQuantity);
            this.numberBuffer.reset();
        }
        const isAccepted = await this.omHandleShortages(order, shortages);
        if (isAccepted && order.lines.includes(line) && line.get_quantity() !== quantity) {
            this.omSetQuantity(line, quantity);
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
                    .filter((line) => line.product_id?.type === "consu")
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

    async openConfigurator(product) {
        const payload = await super.openConfigurator(...arguments);
        const adding = this.omAdding;
        if (!payload || !adding || adding.product.id !== product.id || product.isCombo()) {
            return payload;
        }
        adding.product =
            this.models["product.product"].find(
                (variant) =>
                    variant.raw?.product_template_variant_value_ids?.length > 0 &&
                    variant.raw.product_template_variant_value_ids.every((value) =>
                        payload.attribute_value_ids.includes(value)
                    )
            ) || product;
        if (
            !adding.isWeighed &&
            !(await this.omCheckAddedProduct(
                adding.order,
                adding.product,
                payload.qty || adding.quantity
            ))
        ) {
            adding.isRefused = true;
            return false;
        }
        return payload;
    },

    /**
     * The products of a combo are chosen: `items` as given by its popup.
     */
    async omCheckCombo(items) {
        const adding = this.omAdding;
        if (!adding || adding.order.shipping_date) {
            return true;
        }
        const added = {};
        for (const item of items) {
            this.omAddNeed(added, item.combo_item_id.product_id, 1);
        }
        const isAccepted = await this.omCheckAdded(adding.order, added);
        adding.isRefused = !isAccepted;
        return isAccepted;
    },

    async weighProduct() {
        const adding = this.omAdding;
        const weight = await super.weighProduct(...arguments);
        if (
            weight &&
            adding?.isWeighed &&
            !(await this.omCheckAddedProduct(adding.order, adding.product, weight))
        ) {
            adding.isRefused = true;
            return false;
        }
        return weight;
    },

    async pay() {
        const order = this.get_order();
        if (order?.canPay() && !(await this.omCheckOrder(order))) {
            return;
        }
        return await super.pay(...arguments);
    },
});
