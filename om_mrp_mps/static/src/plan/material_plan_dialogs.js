import { Component, onWillStart, proxy, t, useProps } from "@odoo/owl";

import { Dialog } from "@web/core/dialog/dialog";

import { formatQuantity } from "./material_plan_utils";

export class PlanDetailsDialog extends Component {
    static template = "om_mrp_mps.PlanDetailsDialog";
    static components = { Dialog };
    props = useProps({
        close: t.function(),
        product: t.string(),
        unit: t.string(),
        period: t.object(),
        load: t.function(),
        open: t.function(),
    });
    number = formatQuantity;

    setup() {
        this.state = proxy({ demand: [], supply: [] });
        onWillStart(async () => Object.assign(this.state, await this.props.load()));
    }

    get title() {
        return `${this.props.product} - ${this.props.period.title}`;
    }

    total(lines) {
        return this.number(lines.reduce((total, line) => total + line.quantity, 0));
    }

    open(line) {
        this.props.close();
        this.props.open(line);
    }
}

export class PlanOrderDialog extends Component {
    static template = "om_mrp_mps.PlanOrderDialog";
    static components = { Dialog };
    props = useProps({
        close: t.function(),
        lines: t.array(),
        confirm: t.function(),
    });
    number = formatQuantity;

    setup() {
        const due = this.props.lines.filter((line) => line.due);
        this.state = proxy({
            all: !due.length,
            chosen: Object.fromEntries(due.map((line) => [line.id, true])),
            busy: false,
        });
    }

    get lines() {
        return this.state.all ? this.props.lines : this.props.lines.filter((line) => line.due);
    }

    get chosen() {
        return this.lines.filter((line) => this.state.chosen[line.id]);
    }

    get allChosen() {
        return this.lines.length > 0 && this.chosen.length === this.lines.length;
    }

    get laterCount() {
        return this.props.lines.filter((line) => !line.due).length;
    }

    toggle(line) {
        this.state.chosen[line.id] = !this.state.chosen[line.id];
    }

    toggleAll() {
        const choose = !this.allChosen;
        for (const line of this.lines) {
            this.state.chosen[line.id] = choose;
        }
    }

    toggleLater() {
        this.state.all = !this.state.all;
    }

    async confirm() {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            await this.props.confirm(this.chosen);
            this.props.close();
        } finally {
            this.state.busy = false;
        }
    }
}
