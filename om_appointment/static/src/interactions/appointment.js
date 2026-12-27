import { registry } from "@web/core/registry";
import { redirect } from "@web/core/utils/urls";
import { Interaction } from "@web/public/interaction";

/**
 * The page works without this: every choice is a link or a form. Here the part that changes is
 * loaded and replaced without leaving the page, and the time zone of the visitor is found.
 */
export class OmAppointment extends Interaction {
    static selector = ".o_om_appointment_page:has(.o_om_appointment)";
    dynamicContent = {
        _root: {
            "t-on-click": this.onClick,
            "t-on-change": this.onChange,
            "t-on-submit": this.onSubmit,
        },
        _window: {
            "t-on-popstate": () => this.load(window.location.href, false),
        },
    };

    setup() {
        this.loading = 0;
    }

    start() {
        this.findTimezone();
    }

    get content() {
        return this.el.querySelector(".o_om_appointment");
    }

    findTimezone() {
        const { guessTz, tz, tzUrl } = this.content.dataset;
        const mine = Intl.DateTimeFormat().resolvedOptions().timeZone;
        if (guessTz && mine && mine !== tz) {
            this.load(tzUrl.replace("TIMEZONE", encodeURIComponent(mine)), false);
        }
    }

    onClick(ev) {
        const link = ev.target.closest("a[data-om-nav]");
        if (!link || ev.ctrlKey || ev.metaKey || ev.shiftKey) {
            return;
        }
        ev.preventDefault();
        this.load(link.href, true);
    }

    onChange(ev) {
        const form = ev.target.closest(".o_om_appointment_options");
        if (form) {
            const params = new URLSearchParams(new FormData(form));
            this.load(`${window.location.pathname}?${params}`, true);
        }
    }

    onSubmit(ev) {
        const button = ev.target.querySelector(".o_om_appointment_submit");
        if (!button || ev.defaultPrevented) {
            return;
        }
        // after the browser has read the form: one click, one booking
        this.waitForTimeout(() => (button.disabled = true), 0);
    }

    async load(url, keep) {
        const number = ++this.loading;
        this.content.classList.add("o_om_appointment_loading");
        let page;
        try {
            const response = await this.waitFor(fetch(url, { credentials: "same-origin" }));
            page = await this.waitFor(response.text());
        } catch {
            redirect(url);
            return;
        }
        if (number !== this.loading) {
            return; // another choice was made meanwhile
        }
        const fresh = new DOMParser()
            .parseFromString(page, "text/html")
            .querySelector(".o_om_appointment");
        if (!fresh) {
            redirect(url);
            return;
        }
        const step = this.content.dataset.step;
        const service = this.services["public.interactions"];
        service.stopInteractions(this.content);
        this.content.replaceWith(document.importNode(fresh, true));
        service.startInteractions(this.content);
        if (keep) {
            window.history.pushState({}, "", url);
        } else {
            window.history.replaceState({}, "", url);
        }
        if (step !== this.content.dataset.step) {
            this.el.scrollIntoView({ block: "start" });
        }
    }
}

registry.category("public.interactions").add("om_appointment.appointment", OmAppointment);
