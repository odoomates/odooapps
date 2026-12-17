import { FileModel } from "@web/core/file_viewer/file_model";
import { useFileViewer } from "@web/core/file_viewer/file_viewer_hook";
import { _t } from "@web/core/l10n/translation";
import { patch } from "@web/core/utils/patch";
import { ImageField } from "@web/views/fields/image/image_field";

/** The image of a field, with the address the field shows it from. */
class FieldImage extends FileModel {
    constructor(name, source) {
        super();
        this.id = source;
        this.name = name;
        this.source = source;
        this.type = "binary";
        this.mimetype = "image/png";
    }

    get defaultSource() {
        return this.source;
    }

    get downloadUrl() {
        return this.source.startsWith("data:") ? this.source : `${this.source}&download=true`;
    }
}

patch(ImageField.prototype, {
    setup() {
        super.setup();
        this.fileViewer = useFileViewer();
    },

    get canPreviewImage() {
        const { record, name } = this.props;
        return Boolean(record.data[name]) && this.state.isValid && !this.env.inDialog;
    },

    /** Show the image at its full size. */
    onImagePreview() {
        const { record, name, previewImage } = this.props;
        const source = this.getUrl(this.fieldType === "many2one" ? previewImage : name);
        const title = record.data.display_name || this.imgAlt || _t("Image");
        this.fileViewer.open(new FieldImage(title, source.includes("?") || source.startsWith("data:") ? source : `${source}?`));
    },
});
