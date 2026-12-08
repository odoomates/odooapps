/** @odoo-module **/

import { SessionSwitchBanner, registerSessionSwitch } from "@om_login_as/banner/session_switch";

/**
 * Shown while an access manager previews Odoo as another user: who is
 * previewed, through which profiles, and the way out. Nothing is saved in a
 * preview; the server refuses it.
 */
export class PreviewBanner extends SessionSwitchBanner {}

PreviewBanner.template = "om_access_manager.PreviewBanner";
PreviewBanner.sessionKey = "om_preview";
PreviewBanner.stopRoute = "/om_access_manager/preview/stop";

registerSessionSwitch({
    Banner: PreviewBanner,
    service: "om_access_preview_start",
    component: "om_access_manager.PreviewBanner",
    storageKey: "om_access_preview",
});
