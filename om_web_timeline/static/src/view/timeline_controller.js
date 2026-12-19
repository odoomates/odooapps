import { Component, signal, t, useProps } from "@odoo/owl";

import { useModel } from "@web/model/model";
import { useSetupAction } from "@web/search/action_hook";
import { CogMenu } from "@web/search/cog_menu/cog_menu";
import { Layout } from "@web/search/layout";
import { SearchBar } from "@web/search/search_bar/search_bar";
import { useSearchBarToggler } from "@web/search/search_bar/search_bar_toggler";
import { standardViewProps } from "@web/views/standard_view_props";

import { TimelineScales } from "../feed/timeline_scales";

export class TimelineController extends Component {
    static template = "om_web_timeline.TimelineController";
    static components = { Layout, CogMenu, SearchBar, TimelineScales };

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
            state: this.props.state?.timelineState,
        });
        useSetupAction({
            rootRef: this.rootRef,
            getLocalState: () => ({ timelineState: this.model.exportState() }),
        });
        this.searchBarToggler = useSearchBarToggler();
    }

    get rendererProps() {
        return {
            model: this.model,
            archInfo: this.props.archInfo,
            openRecord: this.openRecord.bind(this),
        };
    }

    openRecord(resId) {
        const activeIds = this.model.data.groups.flatMap((group) => group.records.map((record) => record.id));
        this.props.selectRecord(resId, { activeIds });
    }
}
