import { SIZES } from "@web/core/ui/ui_utils";
import { patch } from "@web/core/utils/patch";
import { session } from "@web/session";
import { FormController } from "@web/views/form/form_controller";
import { FormRenderer } from "@web/views/form/form_renderer";

/**
 * Where the chatter goes when its position is Automatic (Chatter Position, in My Preferences).
 *
 * Odoo puts the chatter beside the form on a wide screen, judged by the width of the window. The
 * sidebar of the theme takes part of that width, so a form beside its chatter could be left too
 * narrow for its lines: the chatter goes below the form when the room left beside the sidebar is
 * narrower than a wide screen. A position the user chose (below or beside) is left as it is.
 */
function sidebarLeavesNoRoom(ui) {
    const automatic = (session.om_chatter_position || "auto") === "auto";
    if (!automatic || ui.size < SIZES.XXL || !document.body.classList.contains("o_pro")) {
        return false;
    }
    const sidebar = document.querySelector(".o_pro_sidebar");
    const xxl = 1534; // Odoo's wide screen
    return window.innerWidth - (sidebar?.offsetWidth || 0) < xxl;
}

patch(FormRenderer.prototype, {
    mailLayout() {
        const layout = super.mailLayout(...arguments);
        if (!this.env.inDialog && sidebarLeavesNoRoom(this.uiService)) {
            return { SIDE_CHATTER: "BOTTOM_CHATTER", COMBO: "BOTTOM_CHATTER", EXTERNAL_COMBO_XXL: "EXTERNAL_COMBO" }[layout] || layout;
        }
        return layout;
    },
});

patch(FormController.prototype, {
    get className() {
        const result = super.className;
        if (!this.env.inDialog && sidebarLeavesNoRoom(this.ui)) {
            delete result["o_xxl_form_view h-100"];
            result.o_pro_chatter_below = true;
        }
        return result;
    },
});
