import { Component, onWillStart, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { _t } from "@web/core/l10n/translation";
import { fuzzyLookup } from "@web/core/utils/search";
import { useService } from "@web/core/utils/hooks";

/**
 * Choose the kind of record (the model) to link to.
 */
export class KnowledgeRecordLinkDialog extends Component {
    static template = "om_knowledge.RecordLinkDialog";
    static components = { Dialog };
    static props = {
        close: Function,
        onSelectModel: Function,
        title: { type: String, optional: true },
    };

    setup() {
        this.orm = useService("orm");
        this.state = useState({ models: [], search: "" });
        onWillStart(async () => {
            this.state.models = await this.orm.call("om.knowledge.article", "get_linkable_models", []);
        });
    }

    get defaultTitle() {
        return _t("Link to a Record");
    }

    get filteredModels() {
        const search = this.state.search.trim();
        if (!search) {
            return this.state.models;
        }
        return fuzzyLookup(search, this.state.models, (model) => `${model.name} ${model.model}`);
    }

    onInput(ev) {
        this.state.search = ev.target.value;
    }

    select(model) {
        this.props.close();
        this.props.onSelectModel(model);
    }
}
