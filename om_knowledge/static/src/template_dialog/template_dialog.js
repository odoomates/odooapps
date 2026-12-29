import { Component, onWillStart, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";

/**
 * Pick a template, or a blank page, for a new article of the Workspace or of the Private section.
 */
export class KnowledgeTemplateDialog extends Component {
    static template = "om_knowledge.TemplateDialog";
    static components = { Dialog };
    static props = {
        close: Function,
        onSelect: Function,
    };

    setup() {
        this.orm = useService("orm");
        this.state = useState({ templates: [], section: "workspace", busy: false });
        onWillStart(async () => {
            this.state.templates = await this.orm.searchRead(
                "om.knowledge.template",
                [],
                ["name", "icon", "description"]
            );
        });
    }

    setSection(section) {
        this.state.section = section;
    }

    async select(templateId) {
        if (this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            await this.props.onSelect(templateId, this.state.section);
        } finally {
            this.props.close();
        }
    }
}
