import { Component, t, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";

const SHOWN = 3;

/**
 * The users of a profile do not see an app: says so, with the two ways to give
 * it to them, through the profile or on their own form.
 */
export class MissingAccess extends Component {
    static template = "om_access_manager.MissingAccess";
    props = useProps({
        access: t.object(), // see MenuTreeField.missingAccess
        disabled: t.boolean().optional(),
        giveInProfile: t.function(),
        giveToUsers: t.function(),
    });

    get users() {
        const { users } = this.props.access;
        const names = users.slice(0, SHOWN).join(", ");
        return users.length > SHOWN ? _t("%(names)s and %(count)s more", { names, count: users.length - SHOWN }) : names;
    }
}
