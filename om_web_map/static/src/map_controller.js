import { Component, signal, t, useProps } from "@odoo/owl";

import { useService } from "@web/core/utils/hooks";
import { useModel } from "@web/model/model";
import { useSetupAction } from "@web/search/action_hook";
import { CogMenu } from "@web/search/cog_menu/cog_menu";
import { Layout } from "@web/search/layout";
import { usePager } from "@web/search/pager_hook";
import { SearchBar } from "@web/search/search_bar/search_bar";
import { useSearchBarToggler } from "@web/search/search_bar/search_bar_toggler";
import { standardViewProps } from "@web/views/standard_view_props";

export class MapController extends Component {
    static template = "om_web_map.MapController";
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
        });
        this.panelOpen = signal(!useService("ui").isSmall);
        useSetupAction({ rootRef: this.rootRef });
        usePager(() => {
            const { offset, limit } = this.model.meta;
            return {
                offset,
                limit,
                total: this.model.data.length,
                onUpdate: ({ offset, limit }) => this.model.load({ offset, limit }),
            };
        });
        this.searchBarToggler = useSearchBarToggler();
    }

    get rendererProps() {
        return {
            model: this.model,
            archInfo: this.props.archInfo,
            panelOpen: this.panelOpen(),
            openRecord: this.openRecord.bind(this),
        };
    }

    togglePanel() {
        this.panelOpen.set(!this.panelOpen());
    }

    openRecord(record) {
        const activeIds = this.model.data.records.map((r) => r.id);
        this.props.selectRecord(record.id, { activeIds });
    }
}
