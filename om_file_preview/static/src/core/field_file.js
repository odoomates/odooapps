import { FileModel } from "@web/core/file_viewer/file_model";
import { url } from "@web/core/utils/urls";
import { guessMimetype } from "./file_kinds";

/** A file kept in a binary field of a record, as the viewer of Odoo takes it. */
export class FieldFile extends FileModel {
    constructor({ resModel, resId, field, name, mimetype, unique, filenameField }) {
        super();
        Object.assign(this, { resModel, resId, field, name, unique, filenameField });
        this.id = `${resModel}-${resId}-${field}`;
        this.type = "binary";
        this.mimetype = mimetype || guessMimetype(name);
    }

    get urlRoute() {
        return this.isImage ? "/web/image" : "/web/content";
    }

    get urlQueryParams() {
        const params = { model: this.resModel, id: this.resId, field: this.field, filename: this.name };
        if (this.filenameField) {
            params.filename_field = this.filenameField;
        }
        if (this.unique) {
            params.unique = this.unique;
        }
        return params;
    }

    get previewUrl() {
        return url("/web/content", this.urlQueryParams);
    }

    get previewSource() {
        return { model: this.resModel, res_id: this.resId, field: this.field };
    }
}
