import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";
import { deserializeDate, serializeDate } from "@web/core/l10n/dates";
import { _t } from "@web/core/l10n/translation";

/** How fast the kitchen was on a day: read by the cooks, on their screen. */
export class KitchenStatistics extends Component {
    static template = "om_pos_kitchen.Statistics";

    props = useProps({ load: t.function(), close: t.function() });

    setup() {
        this.state = proxy({ data: null, error: null });
        onWillStart(() => this.open(false));
    }

    async open(day) {
        const request = (this.request = {});
        try {
            const data = await this.props.load(day);
            if (this.request === request) {
                Object.assign(this.state, { data, error: null });
            }
        } catch (error) {
            this.state.error = error?.data?.message || _t("No connection: the figures cannot be read now.");
        }
    }

    move(days) {
        return this.open(serializeDate(deserializeDate(this.state.data.day).plus({ days })));
    }

    onDay(ev) {
        if (ev.target.value) {
            return this.open(ev.target.value);
        }
    }

    get isToday() {
        return this.state.data.day === this.state.data.today;
    }

    number(value) {
        return String(Math.round((value || 0) * 100) / 100);
    }

    /** Minutes and seconds, like on the cards. */
    time(minutes) {
        if (minutes === null || minutes === undefined) {
            return "–";
        }
        const seconds = Math.round(minutes * 60);
        return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
    }

    share(part, total) {
        return total ? `${Math.round((part / total) * 100)}%` : "–";
    }

    get tiles() {
        const { totals, previous } = this.state.data;
        const tile = (id, label, value) => ({ id, label, value: value(totals), previous: value(previous) });
        return [
            tile("orders", _t("Orders done"), (day) => this.number(day.orders)),
            tile("dishes", _t("Dishes done"), (day) => this.number(day.dishes)),
            tile("dish_average", _t("Average time of a dish"), (day) => this.time(day.dish_average)),
            tile("dish_slowest", _t("Slowest 5% of the dishes, from"), (day) => this.time(day.dish_slowest)),
            tile("order_average", _t("Average time of an order"), (day) => this.time(day.order_average)),
            tile("order_slowest", _t("Slowest 5% of the orders, from"), (day) => this.time(day.order_slowest)),
            tile("late_orders", _t("Late orders"), (day) => this.share(day.late_orders, day.orders)),
            tile("late_dishes", _t("Late dishes"), (day) => this.share(day.late_dishes, day.dishes)),
        ];
    }

    /** One column per hour from the first to the last one, also those without a dish. */
    get hours() {
        const rows = new Map(this.state.data.hours.map((row) => [row.hour, row]));
        const all = [...rows.keys()];
        const most = Math.max(...this.state.data.hours.map((row) => row.dishes));
        const hours = [];
        for (let hour = Math.min(...all); hour <= Math.max(...all); hour++) {
            const { dishes, late, average } = rows.get(hour) || { dishes: 0, late: 0, average: null };
            const label = `${hour}:00`;
            hours.push({
                hour, label, dishes, average,
                height: (dishes / most) * 100,
                late: dishes ? (late / dishes) * 100 : 0,
                title: _t("%(hour)s: %(dishes)s dishes, %(late)s late, %(time)s on average", {
                    hour: label, dishes: this.number(dishes), late: this.number(late), time: this.time(average),
                }),
            });
        }
        return hours;
    }
}
