import { Component, onWillStart, t, useProps } from "@odoo/owl";
import { loadBundle } from "@web/core/assets";
import { registry } from "@web/core/registry";

/** Loads the code of the preview the first time a file is opened. */
export class FilePreviewLoader extends Component {
    static template = "om_file_preview.FilePreviewLoader";
    props = useProps({
        file: t.any(),
        compact: t.boolean().optional(false),
    });

    setup() {
        onWillStart(async () => {
            await loadBundle("om_file_preview.assets_preview");
            this.FilePreview = registry.category("lazy_components").get("om_file_preview.FilePreview");
        });
    }
}
