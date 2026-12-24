import { Component, usePlugin } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { session } from "@web/session";

import { AiAssistantPlugin } from "./assistant_plugin";

export class AiAssistantButton extends Component {
    static template = "om_ai_assistant.Button";

    assistant = usePlugin(AiAssistantPlugin);
}

if (session.om_ai_assistant) {
    registry.category("systray").add(
        "om_ai_assistant.Button",
        { Component: AiAssistantButton },
        { sequence: 30 }
    );
}
