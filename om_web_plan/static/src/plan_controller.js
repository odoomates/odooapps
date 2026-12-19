import { Component, signal, t, useProps } from "@odoo/owl";

import { useModel } from "@web/model/model";
import { useSetupAction } from "@web/search/action_hook";
import { CogMenu } from "@web/search/cog_menu/cog_menu";
import { Layout } from "@web/search/layout";
import { SearchBar } from "@web/search/search_bar/search_bar";
import { useSearchBarToggler } from "@web/search/search_bar/search_bar_toggler";
import { standardViewProps } from "@web/views/standard_view_props";

export class PlanController extends Component {
    static template = "om_web_plan.PlanController";
    static components = { Layout, CogMenu, SearchBar };

    props = useProps({
        ...standardViewProps,
        Model: t.function(),
        Renderer: t.function(),
        archInfo: t.object(),
        buttonTemplate: t.string(),
        selectRecord: t.function().optional(() => () => {}),
    });

    rootRef = signal.ref();

    setup() {
        this.model = useModel(this.props.Model, {
            archInfo: this.props.archInfo,
            resModel: this.props.resModel,
            fields: this.props.fields,
            state: this.props.state?.planState,
        });
        this.editMode = signal(false);
        useSetupAction({
            rootRef: this.rootRef,
            getLocalState: () => ({ planState: this.model.exportState() }),
        });
        this.searchBarToggler = useSearchBarToggler();
    }

    get canEdit() {
        return this.model.canWrite && Boolean(this.model.data.plan);
    }

    get rendererProps() {
        return {
            model: this.model,
            archInfo: this.props.archInfo,
            editMode: this.canEdit && this.editMode(),
            openRecord: this.openRecord.bind(this),
        };
    }

    toggleEdit() {
        this.editMode.set(!this.editMode());
    }

    openRecord(record) {
        const activeIds = this.model.data.records.map((r) => r.id);
        this.props.selectRecord(record.id, { activeIds });
    }
}
