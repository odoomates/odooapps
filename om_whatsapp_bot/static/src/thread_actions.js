import { registerThreadAction } from "@mail/core/common/thread_actions";
import { _t } from "@web/core/l10n/translation";

async function switchBot(channel, owner, method, message) {
    const { orm, notification } = owner.env.services;
    channel.om_bot_state = await orm.call("discuss.channel", method, [[channel.id]]);
    notification.add(message, { type: "info" });
}

/** A person answers this WhatsApp customer: the bot stops. */
registerThreadAction("om-whatsapp-bot-take-over", {
    condition: ({ channel }) =>
        channel?.channel_type === "om_social" && channel.om_bot_state === "bot",
    icon: "back_hand",
    name: _t("Take Over from the Bot"),
    onSelected: ({ channel, owner }) =>
        switchBot(
            channel,
            owner,
            "om_bot_action_take_over",
            _t("You answer this customer now: the bot stopped.")
        ),
    sequence: 7,
    sequenceQuick: 26,
});

/** The bot answers this WhatsApp customer again. */
registerThreadAction("om-whatsapp-bot-give-back", {
    condition: ({ channel }) =>
        channel?.channel_type === "om_social" && channel.om_bot_state === "person",
    icon: "undo",
    name: _t("Give Back to the Bot"),
    onSelected: ({ channel, owner }) =>
        switchBot(
            channel,
            owner,
            "om_bot_action_give_back",
            _t("The bot answers the next message of this customer.")
        ),
    sequence: 7,
    sequenceQuick: 26,
});
