/** @odoo-module **/

import { Component } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { sprintf } from "@web/core/utils/strings";

const SHOWN = 3;

/**
 * The users of a profile do not see an app: says so, with the two ways to give
 * it to them, through the profile or on their own form.
 */
export class MissingAccess extends Component {
    static template = "om_access_manager.MissingAccess";
    static props = {
        access: Object, // see MenuTreeField.missingAccess
        disabled: { type: Boolean, optional: true },
        giveInProfile: Function,
        giveToUsers: Function,
    };

    get users() {
        const { users } = this.props.access;
        const names = users.slice(0, SHOWN).join(", ");
        return users.length > SHOWN ? sprintf(_t("%(names)s and %(count)s more"), { names, count: users.length - SHOWN }) : names;
    }
}
