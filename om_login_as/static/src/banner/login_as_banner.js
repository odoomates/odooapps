/** @odoo-module **/

import { SessionSwitchBanner, registerSessionSwitch } from "./session_switch";

/**
 * Shown while a Settings user works as another user: who, by whom, and the
 * way back.
 */
export class LoginAsBanner extends SessionSwitchBanner {}

LoginAsBanner.template = "om_login_as.LoginAsBanner";
LoginAsBanner.sessionKey = "om_login_as";
LoginAsBanner.stopRoute = "/om_login_as/stop";

registerSessionSwitch({
    Banner: LoginAsBanner,
    service: "om_login_as_start",
    component: "om_login_as.LoginAsBanner",
    storageKey: "om_login_as",
});
