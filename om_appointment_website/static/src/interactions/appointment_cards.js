import { registry } from "@web/core/registry";
import { Interaction } from "@web/public/interaction";

/** The building block shows what can be booked now: only a link to the list is saved in the page. */
export class OmAppointmentCards extends Interaction {
    static selector = ".s_om_appointment";

    async willStart() {
        const params = new URLSearchParams({ type_id: this.el.dataset.typeId || "" });
        try {
            const response = await this.waitFor(fetch(`/appointment/snippet/cards?${params}`));
            this.cards = response.ok ? (await this.waitFor(response.text())).trim() : "";
        } catch {
            this.cards = "";
        }
    }

    start() {
        const target = this.el.querySelector(".s_om_appointment_cards");
        if (!target || !this.cards) {
            return;
        }
        const saved = [...target.childNodes];
        target.replaceChildren(
            ...new DOMParser().parseFromString(this.cards, "text/html").body.childNodes
        );
        this.registerCleanup(() => target.replaceChildren(...saved));
    }
}

registry.category("public.interactions").add("om_appointment_website.cards", OmAppointmentCards);
registry.category("public.interactions.edit").add("om_appointment_website.cards", {
    Interaction: OmAppointmentCards,
});
