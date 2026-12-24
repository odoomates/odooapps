import { registry } from "@web/core/registry";
import { PublicScreen } from "@om_screen_media/public_screen";

/**
 * The display of the waiting room: it shows numbers and counters only.
 */
export class QueueDisplay extends PublicScreen {
    static template = "om_queue.Display";
    busType = "om_queue";
    known = null;

    get url() {
        return `/queue/${this.props.screenId}/display/${this.props.accessToken}/data`;
    }

    onData(data) {
        // a call is new when its token was not at a counter, or was called once more
        const known = new Map(data.serving.map((token) => [token.id, token.calls]));
        if (this.known) {
            const calls = data.serving
                .filter((token) => token.state === "called" && (this.known.get(token.id) || 0) < token.calls)
                .reverse();
            for (const token of calls) {
                this.call(token, data.screen);
            }
        }
        this.known = known;
    }

    get main() {
        return this.state.data.serving[0];
    }

    get others() {
        return this.state.data.serving.slice(1);
    }

    colorClass(token) {
        return `o_om_queue_color_${token.color || 0}`;
    }
}

registry.category("public_components").add("om_queue.display", QueueDisplay);
