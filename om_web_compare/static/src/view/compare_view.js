import { registry } from "@web/core/registry";
import { CompareArchParser } from "./compare_arch_parser";
import { CompareController } from "./compare_controller";
import { CompareModel } from "./compare_model";
import { CompareRenderer } from "./compare_renderer";

export const compareView = {
    type: "compare",
    ArchParser: CompareArchParser,
    Controller: CompareController,
    Model: CompareModel,
    Renderer: CompareRenderer,
    buttonTemplate: "om_web_compare.CompareController.Buttons",
    searchMenuTypes: [],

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

registry.category("views").add("compare", compareView);
