/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { sprintf } from "@web/core/utils/strings";

const { Component } = owl;

const SHOWN = 3;

/**
 * The users of a profile do not see an app: says so, with the two ways to give
 * it to them, through the profile or on their own form. The menu tree does it,
 * on an event.
 */
export class MissingAccess extends Component {
    get users() {
        const { users } = this.props.access;
        const names = users.slice(0, SHOWN).join(", ");
        return users.length > SHOWN ? sprintf(_t("%(names)s and %(count)s more"), { names, count: users.length - SHOWN }) : names;
    }

    giveInProfile() {
        this.trigger("om-give-in-profile");
    }

    giveToUsers() {
        this.trigger("om-give-to-users");
    }
}

MissingAccess.template = "om_access_manager.MissingAccess";
