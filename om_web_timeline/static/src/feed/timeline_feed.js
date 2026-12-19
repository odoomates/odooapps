import { Component, onMounted, onPatched, onWillUnmount, signal, t, useProps } from "@odoo/owl";

/**
 * Events on a vertical line, newest first, under the headers of their period. The next page is
 * asked when the end of the list comes into view, or with the "Load more" button.
 */
export class TimelineFeed extends Component {
    static template = "om_web_timeline.TimelineFeed";

    props = useProps({
        periods: t.array(),
        onOpen: t.function(),
        hasMore: t.boolean().optional(() => false),
        loading: t.boolean().optional(() => false),
        onLoadMore: t.function().optional(() => () => {}),
        showSource: t.boolean().optional(() => false),
    });

    sentinelRef = signal.ref();

    setup() {
        this.observed = null;
        this.observer = null;
        onMounted(() => this.observe());
        onPatched(() => this.observe());
        onWillUnmount(() => this.observer?.disconnect());
    }

    observe() {
        const el = this.sentinelRef();
        if (el === this.observed) {
            return;
        }
        this.observer?.disconnect();
        this.observed = el;
        if (!el || typeof IntersectionObserver === "undefined") {
            return;
        }
        this.observer = new IntersectionObserver((entries) => {
            if (entries.some((entry) => entry.isIntersecting)) {
                this.loadMore();
            }
        });
        this.observer.observe(el);
    }

    loadMore() {
        if (this.props.hasMore && !this.props.loading) {
            this.props.onLoadMore();
        }
    }
}
