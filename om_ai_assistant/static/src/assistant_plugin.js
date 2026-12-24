import { computed, Plugin, signal } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { services } from "@web/core/services";

const OPEN_KEY = "om_ai_assistant.open";

/**
 * What the panel, its button and the views share: whether the panel is open,
 * and the views on the screen, the last one shown being the one it is about.
 */
export class AiAssistantPlugin extends Plugin {
    isOpen = signal(browser.localStorage.getItem(OPEN_KEY) === "1");
    views = signal([]);
    view = computed(() => this.views().at(-1) || null);
    // an answer came while the panel was closed
    hasNews = signal(false);

    toggle(open = !this.isOpen()) {
        this.isOpen.set(open);
        browser.localStorage.setItem(OPEN_KEY, open ? "1" : "0");
        if (open) {
            this.hasNews.set(false);
        }
    }

    /** @returns {Function} to call when the view leaves the screen */
    register(view) {
        this.views.set([...this.views(), view]);
        return () => this.views.set(this.views().filter((other) => other !== view));
    }
}

services.add(AiAssistantPlugin);
