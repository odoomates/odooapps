import { registry } from "@web/core/registry";
import { PlanArchParser } from "./plan_arch_parser";
import { PlanController } from "./plan_controller";
import { PlanModel } from "./plan_model";
import { PlanRenderer } from "./plan_renderer";

export const planView = {
    type: "plan",
    ArchParser: PlanArchParser,
    Controller: PlanController,
    Model: PlanModel,
    Renderer: PlanRenderer,
    buttonTemplate: "om_web_plan.PlanController.Buttons",
    searchMenuTypes: ["filter", "favorite"],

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

registry.category("views").add("plan", planView);
