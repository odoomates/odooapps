/** @odoo-module */

import { Chrome } from "@point_of_sale/app/pos_app";
import { patch } from "@web/core/utils/patch";
import { onWillDestroy } from "@odoo/owl";
import { isDashUi, isModernUi, isTouchUi, uiStyle } from "@om_pos_ui/app/pos_ui_utils";
import { applyCustomColors } from "@om_pos_ui/app/custom_colors";

/**
 * The look is set by classes on <body>, so the dialogs (rendered outside the
 * POS root) follow the same theme. The custom colours of the config are CSS
 * variables on <body> for the same reason.
 */
patch(Chrome.prototype, {
    setup() {
        super.setup(...arguments);
        const config = this.pos.config;
        if (!isModernUi(config)) {
            return;
        }
        const body = document.body;
        const style = uiStyle(config);
        const dash = isDashUi(config);
        let categories = config.om_ui_category_position || "side";
        if (dash) {
            categories = ["bigtouch", "restaurant"].includes(style) ? "top" : "side";
        }
        const classes = [
            "om-pos-ui",
            `om-density-${config.om_ui_density || "comfortable"}`,
            `om-cat-${categories}`,
        ];
        if (isTouchUi(config)) {
            classes.push("om-touch");
        }
        if (dash) {
            classes.push("om-dash", `om-dash-${style}`);
        }
        body.classList.add(...classes);
        const mode = style === "elegant" ? "dark" : config.om_ui_color_mode || "light";
        let media = null;
        let customVars = [];
        const applyDark = () => {
            const dark = mode === "dark" || (mode === "auto" && media?.matches);
            body.classList.toggle("om-dark", Boolean(dark));
            if (config.om_ui_custom_colors || customVars.length) {
                customVars = applyCustomColors(body, config, Boolean(dark), customVars);
            }
        };
        if (mode === "auto" && window.matchMedia) {
            media = window.matchMedia("(prefers-color-scheme: dark)");
            media.addEventListener("change", applyDark);
        }
        applyDark();
        onWillDestroy(() => {
            media?.removeEventListener("change", applyDark);
            body.classList.remove(...classes, "om-dark");
            if (customVars.length) {
                customVars = applyCustomColors(body, {}, false, customVars);
            }
        });
    },
});
