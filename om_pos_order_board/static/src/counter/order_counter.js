import { Component, onMounted, onWillStart, onWillUnmount, proxy, usePlugin, useProps } from "@odoo/owl";
import { BusPlugin } from "@bus/services/bus_plugin";
import { browser } from "@web/core/browser/browser";
import { deserializeDateTime } from "@web/core/l10n/dates";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

const BOARD_KEY = "om_pos_order_board.board";
const POLL_DELAY = 20000;

/** The pick-up counter: one tap on a ready order when the customer has it. */
export class OrderCounter extends Component {
    static template = "om_pos_order_board.Counter";

    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.bus = usePlugin(BusPlugin);
        this.state = proxy({ boards: [], data: null, busy: false, now: Date.now() });
        this.onBusMessage = (payload) => {
            if (this.state.data && payload.screen_id === this.state.data.board.id) {
                this.reload();
            }
        };
        onWillStart(() => this.start());
        onMounted(() => {
            this.bus.subscribe("om_pos_order_board", this.onBusMessage);
            this.poll = browser.setInterval(() => this.reload(), POLL_DELAY);
        });
        onWillUnmount(() => {
            this.leaveChannel();
            this.bus.unsubscribe("om_pos_order_board", this.onBusMessage);
            browser.clearInterval(this.poll);
        });
    }

    async start() {
        this.state.boards = await this.orm.call("om.pos.order.board", "get_boards", []);
        const ids = this.state.boards.map((board) => board.id);
        const wanted = this.props.action.context?.om_pos_order_board_id;
        const stored = Number(browser.localStorage.getItem(BOARD_KEY));
        const boardId = [wanted, stored].find((id) => ids.includes(id)) || ids[0];
        if (boardId) {
            await this.openBoard(boardId);
        }
    }

    async openBoard(boardId) {
        boardId = Number(boardId);
        browser.localStorage.setItem(BOARD_KEY, String(boardId));
        this.setData(await this.orm.call("om.pos.order.board", "get_counter", [boardId]));
    }

    leaveChannel() {
        if (this.channel) {
            this.bus.deleteChannel(this.channel);
            this.channel = null;
        }
    }

    setData(data) {
        this.clockOffset = deserializeDateTime(data.now).toMillis() - Date.now();
        this.state.now = Date.now();
        this.state.data = data;
        if (this.channel !== data.board.channel) {
            this.leaveChannel();
            this.channel = data.board.channel;
            this.bus.addChannel(this.channel);
        }
    }

    async reload() {
        if (!this.state.data || this.state.busy) {
            return;
        }
        const boardId = this.state.data.board.id;
        try {
            const data = await this.orm.silent.call("om.pos.order.board", "get_counter", [boardId]);
            if (!this.state.busy && boardId === this.state.data.board.id) {
                this.setData(data);
            }
        } catch {
            // the next check reads it again
        }
    }

    /** collect_order, restore_order or call_order */
    async act(method, order) {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            this.setData(await this.orm.call("om.pos.order.board", method, [[this.state.data.board.id], order.id]));
        } finally {
            this.state.busy = false;
        }
    }

    /** Minutes since the order is ready. */
    minutes(order) {
        const since = this.state.now + this.clockOffset - deserializeDateTime(order.ready_date).toMillis();
        return Math.max(Math.floor(since / 60000), 0);
    }
}

registry.category("actions").add("om_pos_order_board.counter", OrderCounter);
