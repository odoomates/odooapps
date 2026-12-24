import { registry } from "@web/core/registry";
import { PublicScreen } from "@om_screen_media/public_screen";

const LINE_NUMBERS = 6;

/** The screen of the customers: the numbers of their orders, in preparation and ready. */
export class OrderBoard extends PublicScreen {
    static template = "om_pos_order_board.Display";
    busType = "om_pos_order_board";
    known = null;

    get url() {
        return `/order-board/${this.props.screenId}/${this.props.accessToken}/data`;
    }

    onData(data) {
        const known = new Map(data.ready.map((order) => [order.id, order.calls]));
        if (this.known) {
            for (const order of [...data.ready].reverse()) {
                if ((this.known.get(order.id) || 0) < order.calls) {
                    this.call(order, data.screen);
                }
            }
        }
        // an order that left and comes back without a new call stays silent
        this.known = new Map([...(this.known || []), ...known]);
    }

    /** The numbers become smaller when there are many of them. */
    sizeClass(orders) {
        return orders.length > 16 ? "o_om_order_board_many" : orders.length > 8 ? "o_om_order_board_some" : "";
    }

    /** The last ready numbers, for the line under the media. */
    get lastReady() {
        return this.state.data.ready.slice(0, LINE_NUMBERS);
    }
}

registry.category("public_components").add("om_pos_order_board.display", OrderBoard);
