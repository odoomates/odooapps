import { Message } from "@mail/core/common/message";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";

/** A click on the status of a failed or waiting message of the user offers to send it again. */
patch(Message.prototype, {
    /** The ticks of a message sent: one when sent, two when delivered, blue when read. */
    get socialTicks() {
        const notification = this.message.notification_ids.find((n) => n.isSocial);
        if (!notification || !["pending", "sent"].includes(notification.notification_status)) {
            return null;
        }
        const read = Boolean(notification.om_social_read);
        return { double: read || notification.notification_status === "sent", read, title: notification.statusTitle };
    },
    /** The message waiting for its next try, after the provider refused it for a moment. */
    get socialRetry() {
        return this.message.notification_ids.find((n) => n.socialWillRetry);
    },
    onClickNotification(ev) {
        const waiting = this.socialRetry;
        const failure = waiting || this.message.failureNotifications.find((n) => n.isSocial);
        if (!failure || !this.message.isSelfAuthored) {
            return super.onClickNotification(ev);
        }
        const { action, dialog, orm } = this.env.services;
        dialog.add(ConfirmationDialog, {
            title: _t("%(channel)s message not sent", { channel: failure.label }),
            body: waiting
                ? waiting.statusTitle
                : _t("%(reason)s\n\nSend it again?", { reason: failure.failureMessage }),
            confirmLabel: waiting ? _t("Send Now") : _t("Send Again"),
            confirm: async () => {
                const next = await orm.call("mail.message", "action_om_social_retry", [[this.message.id]]);
                if (next) {
                    await action.doAction(next);
                }
            },
            cancel: () => {},
        });
    },
});
