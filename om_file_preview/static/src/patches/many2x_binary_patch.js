import { FileModel } from "@web/core/file_viewer/file_model";
import { useFileViewer } from "@web/core/file_viewer/file_viewer_hook";
import { patch } from "@web/core/utils/patch";
import { Many2XBinary } from "@web/views/fields/many2x_binary/many2x_binary";

patch(Many2XBinary.prototype, {
    setup() {
        super.setup();
        this.fileViewer = useFileViewer();
    },

    getViewerFile({ id, name, mimetype }) {
        return Object.assign(new FileModel(), { id, name, mimetype, type: "binary" });
    },

    isViewable(file) {
        return this.getViewerFile(file).isViewable;
    },

    /** Open the file instead of downloading it, with the other files of the field next to it. */
    onFileClick(ev, file) {
        const files = this.props.files.map((other) => this.getViewerFile(other));
        const viewerFile = files.find((other) => other.id === file.id);
        if (!viewerFile?.isViewable || ev.ctrlKey || ev.metaKey) {
            return;
        }
        ev.preventDefault();
        ev.stopPropagation();
        this.fileViewer.open(viewerFile, files);
    },
});
