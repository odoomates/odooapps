import { _t } from "@web/core/l10n/translation";
import { loadLib, PreviewError } from "../utils";

const MAX_PAGES = 100;

const toBlob = (canvas) => new Promise((resolve) => canvas.toBlob(resolve, "image/png"));

async function readTiff(buffer) {
    const UTIF = await loadLib("utif/utif.min.js", "UTIF");
    const pages = UTIF.decode(buffer).filter((page) => page.t256);
    const blobs = [];
    for (const page of pages.slice(0, MAX_PAGES)) {
        UTIF.decodeImage(buffer, page);
        if (!page.width || !page.height) {
            continue;
        }
        const canvas = document.createElement("canvas");
        canvas.width = page.width;
        canvas.height = page.height;
        const pixels = new Uint8ClampedArray(UTIF.toRGBA8(page));
        canvas.getContext("2d").putImageData(new ImageData(pixels, page.width, page.height), 0, 0);
        blobs.push(await toBlob(canvas));
    }
    return blobs;
}

async function readHeic(buffer) {
    const HeicTo = await loadLib("heic-to/heic-to.js", "HeicTo");
    return [await HeicTo({ blob: new Blob([buffer]), type: "image/jpeg", quality: 0.9 })];
}

export async function renderPhoto({ buffer, extension }) {
    const blobs = await (extension.startsWith("hei") ? readHeic(buffer) : readTiff(buffer));
    if (!blobs.length) {
        throw new PreviewError(_t("There is nothing to show in this file."));
    }
    const urls = blobs.map((blob) => URL.createObjectURL(blob));
    return {
        views: [
            {
                name: "",
                isImage: true,
                render: (doc) =>
                    Promise.all(
                        urls.map((url) => {
                            const image = doc.createElement("img");
                            image.className = "om-image";
                            image.src = url;
                            doc.body.append(image);
                            return image.decode().catch(() => {});
                        })
                    ),
            },
        ],
        release: () => urls.forEach((url) => URL.revokeObjectURL(url)),
    };
}
