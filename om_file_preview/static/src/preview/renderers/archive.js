import { _t } from "@web/core/l10n/translation";
import { entrySize, maxBytes, openZip, PreviewError } from "../utils";

const MAX_FILES = 2000;

export async function renderArchive({ buffer }) {
    const zip = await openZip(buffer);
    const files = [];
    zip.forEach((path, entry) => {
        if (!entry.dir && !/(^|\/)(__MACOSX\/|\.DS_Store$)/.test(path)) {
            files.push({
                name: path,
                size: entrySize(entry),
                async open() {
                    if (entrySize(entry) > maxBytes()) {
                        throw new PreviewError(_t("This file is too large to be shown."));
                    }
                    return entry.async("arraybuffer");
                },
            });
        }
    });
    files.sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));
    return {
        files: files.slice(0, MAX_FILES),
        notice: files.length > MAX_FILES ? _t("Only the first %s files are listed.", MAX_FILES) : "",
    };
}
