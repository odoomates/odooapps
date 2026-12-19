import { registry } from "@web/core/registry";
import { ReviewArchParser } from "./review_arch_parser";
import { ReviewController } from "./review_controller";
import { ReviewModel } from "./review_model";

export const reviewView = {
    type: "review",
    ArchParser: ReviewArchParser,
    Controller: ReviewController,
    Model: ReviewModel,
    searchMenuTypes: ["filter", "favorite"],

    props: (genericProps, view) => {
        const { ArchParser, Model } = view;
        const { arch, relatedModels, resModel } = genericProps;
        return {
            ...genericProps,
            archInfo: new ArchParser().parse(arch, relatedModels, resModel),
            Model,
        };
    },
};

registry.category("views").add("review", reviewView);
