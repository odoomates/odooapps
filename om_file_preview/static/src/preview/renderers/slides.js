import { _t } from "@web/core/l10n/translation";
import { checkZipSize, escapeHtml, htmlView, loadLib, loadZipLib, openZip, PreviewError, sanitize } from "../utils";

const WIDTH = 960;

export const slidesHtml = (slides) =>
    slides
        .map(
            (html, index) =>
                `<div class="om-slide-wrap"><div class="om-slide-number">${escapeHtml(
                    _t("Slide %(number)s of %(total)s", { number: index + 1, total: slides.length })
                )}</div>${html}</div>`
        )
        .join("");

export async function renderSlides({ buffer }) {
    const zip = await openZip(buffer);
    checkZipSize(zip);
    await loadZipLib();
    const presentation = (await zip.file("ppt/presentation.xml")?.async("string")) || "";
    const size = /<p:sldSz\b[^>]*>/.exec(presentation)?.[0] || "";
    const read = (name) => Number(new RegExp(`\\b${name}="(\\d+)"`).exec(size)?.[1]);
    const height = Math.round((WIDTH * (read("cy") || 9)) / (read("cx") || 16));
    const pptxToHtml = await loadLib("pptx-to-html/pptx-to-html.min.js", "pptxToHtml");
    const slides = await pptxToHtml(buffer, { width: WIDTH, height, scaleToFit: true, letterbox: false });
    if (!slides.length) {
        throw new PreviewError(_t("There is nothing to show in this file."));
    }
    const clean = [];
    for (const slide of slides) {
        clean.push(`<div class="om-slide" style="width:${WIDTH}px;height:${height}px">${await sanitize(slide)}</div>`);
    }
    return { views: [htmlView(slidesHtml(clean))] };
}
