import { Component, signal, t, useProps } from "@odoo/owl";

import { useModel } from "@web/model/model";
import { useSetupAction } from "@web/search/action_hook";
import { CogMenu } from "@web/search/cog_menu/cog_menu";
import { Layout } from "@web/search/layout";
import { standardViewProps } from "@web/views/standard_view_props";

export class CompareController extends Component {
    static template = "om_web_compare.CompareController";
    static components = { Layout, CogMenu };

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
            viewId: this.env.config.viewId,
            state: this.props.state?.compareState,
        });
        useSetupAction({
            rootRef: this.rootRef,
            getLocalState: () => ({ compareState: this.model.exportState() }),
        });
    }

    get rendererProps() {
        return {
            model: this.model,
            archInfo: this.props.archInfo,
            openRecord: this.openRecord.bind(this),
        };
    }

    get title() {
        return this.env.config.getDisplayName?.() || this.props.archInfo.string;
    }

    openRecord(resId) {
        this.props.selectRecord(resId, { activeIds: this.model.meta.resIds });
    }

    async onExport() {
        await this.model.downloadXlsx(this.title);
    }
}
