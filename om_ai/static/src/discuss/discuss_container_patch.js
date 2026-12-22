/** @odoo-module **/

import { DiscussContainer } from "@mail/components/discuss_container/discuss_container";
import { patch } from "@web/core/utils/patch";

// Discuss opens the thread it is asked for only the first time it is shown in a
// browser tab: the AI Assistant menu must open the assistant chat every time.
patch(DiscussContainer.prototype, "om_ai.DiscussContainer", {
    setup() {
        this._super(...arguments);
        const params = this.props.action.params || {};
        if (!params.om_ai_assistant || !params.default_active_id) {
            return;
        }
        this.env.services.messaging.modelManager.messagingCreatedPromise.then(async () => {
            await this.messaging.initializedPromise;
            const discuss = this.messaging.discuss;
            if (!discuss.exists()) {
                return;
            }
            discuss.update({ initActiveId: params.default_active_id });
            discuss.openInitThread();
        });
    },
});
