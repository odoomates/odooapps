import { useFileViewer } from "@web/core/file_viewer/file_viewer_hook";
import { patch } from "@web/core/utils/patch";
import { BinaryField } from "@web/views/fields/binary/binary_field";
import { FieldFile } from "@om_file_preview/core/field_file";

patch(BinaryField.prototype, {
    setup() {
        super.setup();
        this.fileViewer = useFileViewer();
    },

    /** The saved file of the field, when the viewer opens such files. */
    get previewFile() {
        const { record, name, fileNameField } = this.props;
        if (!record.resId || !record.data[name] || record.dirty || !this.fileName) {
            return null;
        }
        const file = new FieldFile({
            resModel: record.resModel,
            resId: record.resId,
            field: name,
            name: this.fileName,
            filenameField: fileNameField,
            unique: record.data.write_date?.ts,
        });
        return file.isViewable ? file : null;
    },

    onFilePreview() {
        const file = this.previewFile;
        if (file) {
            this.fileViewer.open(file);
        }
    },
});
