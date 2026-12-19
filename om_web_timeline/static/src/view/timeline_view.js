import { registry } from "@web/core/registry";
import { TimelineArchParser } from "./timeline_arch_parser";
import { TimelineController } from "./timeline_controller";
import { TimelineModel } from "./timeline_model";
import { TimelineRenderer } from "./timeline_renderer";

export const timelineView = {
    type: "timeline",
    ArchParser: TimelineArchParser,
    Controller: TimelineController,
    Model: TimelineModel,
    Renderer: TimelineRenderer,
    buttonTemplate: "om_web_timeline.TimelineController.Buttons",
    searchMenuTypes: ["filter", "groupBy", "favorite"],

    props: (genericProps, view) => {
        const { ArchParser, Model, Renderer, buttonTemplate: viewButtonTemplate } = view;
        const { arch, relatedModels, resModel, buttonTemplate } = genericProps;
        return {
            ...genericProps,
            archInfo: new ArchParser().parse(arch, relatedModels, resModel),
            buttonTemplate: buttonTemplate || viewButtonTemplate,
            Model,
            Renderer,
        };
    },
};

registry.category("views").add("timeline", timelineView);
