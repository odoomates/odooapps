import { Component, onWillStart, proxy, useProps } from "@odoo/owl";

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { KeepLast } from "@web/core/utils/concurrency";
import { useService } from "@web/core/utils/hooks";
import { Pager } from "@web/core/pager/pager";
import { Layout } from "@web/search/layout";
import { useSetupAction } from "@web/search/action_hook";
import { parseFloat } from "@web/views/fields/parsers";
import { FormViewDialog } from "@web/views/view_dialogs/form_view_dialog";
import { SelectCreateDialog } from "@web/views/view_dialogs/select_create_dialog";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

import { PlanDetailsDialog, PlanOrderDialog } from "./material_plan_dialogs";
import { formatQuantity } from "./material_plan_utils";

const PAGE = 40;

export class MaterialPlan extends Component {
    static template = "om_mrp_mps.MaterialPlan";
    static components = { Layout, Pager };
    props = useProps(standardActionServiceProps);
    number = formatQuantity;

    setup() {
        this.orm = useService("orm");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.actionService = useService("action");
        this.keepLast = new KeepLast();
        this.state = proxy({
            data: null,
            warehouseId: null,
            period: null,
            search: "",
            filter: "all",
            offset: 0,
            open: {},
            help: false,
            ...this.props.state?.plan,
        });
        useSetupAction({
            getLocalState: () => {
                const { warehouseId, period, search, filter, offset, open, help } = this.state;
                return { plan: { warehouseId, period, search, filter, offset, open: { ...open }, help } };
            },
        });
        onWillStart(() => this.load());
    }

    // ------------------------------------------------------------------
    // Reading
    // ------------------------------------------------------------------

    get display() {
        return { controlPanel: {} };
    }

    get data() {
        return this.state.data;
    }

    get filters() {
        return [
            { id: "all", label: _t("All") },
            { id: "order", label: _t("To order") },
            { id: "late", label: _t("Late") },
            { id: "short", label: _t("Short") },
            { id: "problem", label: _t("Problems") },
        ];
    }

    get scales() {
        return [
            { id: "day", label: _t("Days") },
            { id: "week", label: _t("Weeks") },
            { id: "month", label: _t("Months") },
        ];
    }

    get rows() {
        const search = this.state.search.trim().toLowerCase();
        return this.data.rows.filter(
            (row) => (!search || row.name.toLowerCase().includes(search)) && this.matches(row, this.state.filter)
        );
    }

    get pageRows() {
        return this.rows.slice(this.state.offset, this.state.offset + PAGE);
    }

    get pageSize() {
        return PAGE;
    }

    matches(row, filter) {
        switch (filter) {
            case "order":
                return row.orders.some((order) => order.can_order);
            case "late":
                return row.orders.some((order) => order.late && order.quantity) || row.projected[0] < 0;
            case "short":
                return row.projected.some((value) => value !== null && value < 0);
            case "problem":
                return Boolean(row.problem);
        }
        return true;
    }

    async load() {
        const data = await this.keepLast.add(
            this.orm.call("om.mps.plan", "get_plan", [this.state.warehouseId || false, this.state.period || false])
        );
        this.state.data = data;
        this.state.warehouseId = data.warehouse_id;
        this.state.period = data.period;
        this.clampOffset();
    }

    clampOffset() {
        if (this.state.offset >= this.rows.length) {
            this.state.offset = 0;
        }
    }

    setPeriod(period) {
        this.state.period = period;
        return this.load();
    }

    setWarehouse(ev) {
        this.state.warehouseId = Number(ev.target.value);
        this.state.offset = 0;
        return this.load();
    }

    setFilter(filter) {
        this.state.filter = filter;
        this.state.offset = 0;
    }

    onSearch(ev) {
        this.state.search = ev.target.value;
        this.state.offset = 0;
    }

    onPage({ offset }) {
        this.state.offset = offset;
    }

    toggle(row) {
        this.state.open[row.id] = !this.state.open[row.id];
    }

    // ------------------------------------------------------------------
    // Lines of a product
    // ------------------------------------------------------------------

    /** The lines that explain the numbers of a product: the empty ones are left out. */
    getLines(row) {
        const kit = row.kind === "kit";
        const lines = [
            { id: "forecast", label: _t("Forecast"), values: row.forecast, edit: "forecast", always: true },
            { id: "left", label: _t("Forecast not ordered yet"), values: row.forecast_left, sign: "-" },
            { id: "customer", label: _t("Customer deliveries"), values: row.customer, sign: "-" },
            { id: "components", label: _t("Components of orders"), values: row.components, sign: "-" },
            {
                id: "planned",
                label: _t("Components of what is to order"),
                values: row.planned_components,
                sign: "-",
            },
            { id: "other", label: _t("Other outgoing"), values: row.other, sign: "-" },
            { id: "incoming", label: _t("Already coming in"), values: row.incoming, sign: "+" },
            {
                id: "byproducts",
                label: _t("By-products of what is to order"),
                values: row.planned_byproducts,
                sign: "+",
            },
        ];
        return lines.filter((line) => line.values || (line.always && (kit || this.data.can_edit)));
    }

    getOrders(row, index) {
        return row.orders.filter((order) => order.bucket === index);
    }

    /** The quantity to order that the planner may change, next to what is ordered with the parent product. */
    getOwnOrder(row, index) {
        return this.getOrders(row, index).find((order) => !order.with_parent);
    }

    getParentQuantity(row, index) {
        return this.getOrders(row, index)
            .filter((order) => order.with_parent)
            .reduce((total, order) => total + order.quantity, 0);
    }

    canType(row, index) {
        return this.data.can_edit && index > 0 && !row.problem && !row.rule && row.kind !== "kit";
    }

    isTyped(row, index) {
        return Boolean(this.getOwnOrder(row, index)?.typed);
    }

    orderTitle(row, index) {
        const hints = [];
        for (const order of this.getOrders(row, index)) {
            if (order.with_parent) {
                hints.push(
                    _t("%(quantity)s made to order, together with the product that needs it", {
                        quantity: this.number(order.quantity),
                    })
                );
                continue;
            }
            hints.push(_t("Needed on %(needed)s, order by %(date)s", { needed: order.needed, date: order.order_by }));
            if (order.arrives_late) {
                hints.push(_t("Ordered today, it arrives late: %s", order.arrival));
            }
            if (order.typed) {
                hints.push(_t("Typed quantity: empty the cell to go back to the suggestion"));
            }
        }
        if (row.rule && hints.length) {
            hints.push(_t("Ordered by the automatic reordering rule %s, not from here", row.rule));
        }
        return hints.join("\n");
    }

    stockClass(row, index) {
        const value = row.projected[index];
        if (value < 0) {
            return "text-danger fw-bold";
        }
        return index > 0 && value < row.safety ? "text-warning" : "";
    }

    stockTitle(row, index) {
        const hints = [_t("Stock at the end of the period")];
        if (row.dips[index]) {
            hints.push(_t("Short during the period, on %s, and covered before its end", row.dips[index]));
        }
        if (row.next_receipt[index]) {
            hints.push(_t("Nothing more to order: the next receipt is on %s", row.next_receipt[index]));
        }
        return hints.join("\n");
    }

    // ------------------------------------------------------------------
    // Typing
    // ------------------------------------------------------------------

    /** Keep the old text in the cell until the plan is computed again: a refused value does not stay there. */
    readCell(ev, before) {
        const text = ev.target.value.trim();
        ev.target.value = before;
        if (!text) {
            return null;
        }
        try {
            return parseFloat(text);
        } catch {
            this.notification.add(_t('"%s" is not a number.', text), { type: "danger" });
            return undefined;
        }
    }

    async onForecast(ev, row, index) {
        const quantity = this.readCell(ev, row.forecast && row.forecast[index] ? this.number(row.forecast[index]) : "");
        if (quantity !== undefined) {
            await this.write("set_forecast", row, index, quantity || 0);
        }
    }

    async onQuantity(ev, row, index) {
        const order = this.getOwnOrder(row, index);
        const quantity = this.readCell(ev, order ? this.number(order.quantity) : "");
        if (quantity !== undefined) {
            await this.write("set_quantity", row, index, quantity);
        }
    }

    async write(method, row, index, quantity) {
        await this.orm.call("om.mps.plan", method, [
            this.data.warehouse_id,
            row.product_id,
            this.data.periods[index].key,
            quantity,
            this.data.period,
        ]);
        await this.load();
    }

    // ------------------------------------------------------------------
    // Actions
    // ------------------------------------------------------------------

    openProduct(row) {
        this.actionService.doAction({
            type: "ir.actions.act_window",
            res_model: "product.product",
            res_id: row.product_id,
            views: [[false, "form"]],
        });
    }

    openForecast(row) {
        this.actionService.doAction("stock.stock_forecasted_product_product_action", {
            additionalContext: {
                active_id: row.product_id,
                active_model: "product.product",
                warehouse_id: row.warehouse_id,
            },
        });
    }

    openSettings(row) {
        this.dialog.add(FormViewDialog, {
            resModel: "om.mps.item",
            resId: row.item_id || false,
            title: _t("Planning of %s", row.name),
            context: { default_product_id: row.product_id, default_warehouse_id: row.warehouse_id },
            canExpand: false,
            size: "md",
            onRecordSaved: () => this.load(),
        });
    }

    openDetails(row, index) {
        this.dialog.add(PlanDetailsDialog, {
            product: row.name,
            unit: row.unit,
            period: this.data.periods[index],
            load: () =>
                this.orm.call("om.mps.plan", "get_details", [
                    this.data.warehouse_id,
                    row.product_id,
                    this.data.periods[index].key,
                    this.data.period,
                ]),
            open: (line) =>
                this.actionService.doAction({
                    type: "ir.actions.act_window",
                    res_model: line.model,
                    res_id: line.res_id,
                    views: [[false, "form"]],
                }),
        });
    }

    addProducts() {
        const planned = this.data.rows.filter((row) => row.item_id).map((row) => row.product_id);
        this.dialog.add(SelectCreateDialog, {
            resModel: "product.product",
            title: _t("Products to Plan"),
            noCreate: true,
            domain: [
                ["type", "=", "consu"],
                ["id", "not in", planned],
                "|",
                ["is_storable", "=", true],
                ["is_kits", "=", true],
            ],
            onSelected: async (productIds) => {
                await this.orm.call("om.mps.plan", "add_products", [this.data.warehouse_id, productIds]);
                await this.load();
            },
        });
    }

    get orderLines() {
        return this.data.rows.flatMap((row) =>
            row.orders
                .filter((order) => order.can_order)
                .map((order) => ({
                    id: `${row.id}-${order.bucket}`,
                    product_id: row.product_id,
                    key: this.data.periods[order.bucket].key,
                    period: this.data.periods[order.bucket].label,
                    name: row.name,
                    unit: row.unit,
                    kind: row.kind_label,
                    ...order,
                }))
        );
    }

    /** @param {Object} [row] the only product to order, or else everything that is due */
    openOrder(row) {
        const lines = this.orderLines.filter((line) => !row || line.product_id === row.product_id);
        this.dialog.add(PlanOrderDialog, { lines, confirm: (chosen) => this.createOrders(chosen) });
    }

    async createOrders(lines) {
        const result = await this.orm.call("om.mps.plan", "create_orders", [
            this.data.warehouse_id,
            lines.map(({ product_id, key, quantity }) => ({ product_id, key, quantity })),
            this.data.period,
        ]);
        await this.load();
        if (result.changed) {
            this.notification.add(
                _t("The plan has changed since you opened it, so nothing was ordered. Check the new quantities."),
                { type: "warning", sticky: true }
            );
            return;
        }
        if (result.created.length) {
            this.notification.add(_t("%s quantities ordered.", result.created.length), {
                type: "success",
                buttons: [
                    {
                        name: _t("Show the orders"),
                        onClick: () =>
                            this.actionService.doAction({
                                type: "ir.actions.act_window",
                                name: _t("Orders from the Plan"),
                                res_model: "om.mps.order",
                                views: [[false, "list"]],
                                domain: [["id", "in", result.created.map((line) => line.id)]],
                            }),
                    },
                ],
            });
        }
        for (const failure of result.failed) {
            this.notification.add(failure.reason, {
                title: _t("Not ordered: %s", failure.product),
                type: "danger",
                sticky: true,
            });
        }
    }
}

registry.category("actions").add("om_mrp_mps_plan", MaterialPlan);
