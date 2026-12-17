import { _t } from "@web/core/l10n/translation";
import { checkZipSize, escapeHtml, htmlView, openZip, passwordError, PreviewError } from "../utils";
import { slidesHtml } from "./slides";

const IMAGE_TYPES = {
    png: "image/png",
    jpg: "image/jpeg",
    jpeg: "image/jpeg",
    gif: "image/gif",
    svg: "image/svg+xml",
    webp: "image/webp",
    bmp: "image/bmp",
};
const SLIDE_WIDTH = 960;
const UNITS = { cm: 96 / 2.54, mm: 96 / 25.4, in: 96, pt: 96 / 72, pc: 16, px: 1 };
const SAFE_VALUE = /^[#\w\s.,%()-]+$/;

const attribute = (node, name) => {
    for (const { localName, value } of node?.attributes || []) {
        if (localName === name) {
            return value;
        }
    }
    return "";
};
const toPixels = (length) => {
    const match = /^(-?[\d.]+)([a-z]+)$/.exec(length || "");
    return match ? Number(match[1]) * (UNITS[match[2]] || 0) : 0;
};

class OpenDocument {
    constructor(zip) {
        this.zip = zip;
        this.images = {};
        this.styles = {};
    }

    async load() {
        const manifest = (await this.zip.file("META-INF/manifest.xml")?.async("string")) || "";
        if (manifest.includes("encryption-data")) {
            throw passwordError();
        }
        const parse = async (path) => {
            const text = await this.zip.file(path)?.async("string");
            return text ? new DOMParser().parseFromString(text, "application/xml") : null;
        };
        this.content = await parse("content.xml");
        this.master = await parse("styles.xml");
        if (!this.content) {
            throw new PreviewError(_t("There is nothing to show in this file."));
        }
        for (const document of [this.master, this.content]) {
            for (const style of document?.getElementsByTagNameNS("*", "style") || []) {
                this.styles[`${attribute(style, "family")}/${attribute(style, "name")}`] = style;
            }
        }
        await Promise.all(
            this.zip.file(/^Pictures[/]/).map(async (entry) => {
                const type = IMAGE_TYPES[entry.name.split(".").pop().toLowerCase()];
                if (type) {
                    this.images[entry.name] = `data:${type};base64,${await entry.async("base64")}`;
                }
            })
        );
    }

    /** The look of a style and of the styles it comes from, as CSS. */
    css(family, name, depth = 0) {
        const style = name && this.styles[`${family}/${name}`];
        if (!style || depth > 10) {
            return {};
        }
        const css = this.css(family, attribute(style, "parent-style-name"), depth + 1);
        const set = (property, value) => {
            if (value && SAFE_VALUE.test(value)) {
                css[property] = value;
            }
        };
        for (const properties of style.children) {
            const read = (attributeName) => attribute(properties, attributeName);
            if (properties.localName === "text-properties") {
                set("color", read("color"));
                set("font-weight", read("font-weight"));
                set("font-style", read("font-style"));
                set("font-size", read("font-size"));
                const lines = [];
                if (read("text-underline-style") && read("text-underline-style") !== "none") {
                    lines.push("underline");
                }
                if (read("text-line-through-style") && read("text-line-through-style") !== "none") {
                    lines.push("line-through");
                }
                set("text-decoration", lines.join(" "));
                set("background-color", read("background-color"));
                if (/^(super|sub)/.test(read("text-position"))) {
                    css["vertical-align"] = read("text-position").startsWith("super") ? "super" : "sub";
                }
            } else if (properties.localName === "paragraph-properties") {
                set("text-align", { start: "left", end: "right" }[read("text-align")] || read("text-align"));
                set("margin-left", read("margin-left"));
                set("text-indent", read("text-indent"));
                set("margin-top", read("margin-top"));
                set("margin-bottom", read("margin-bottom"));
                set("background-color", read("background-color"));
            } else if (properties.localName === "table-cell-properties") {
                set("background-color", read("background-color"));
                set("vertical-align", read("vertical-align"));
            } else if (["graphic-properties", "drawing-page-properties"].includes(properties.localName)) {
                if (read("fill") === "solid") {
                    set("background-color", read("fill-color"));
                } else if (read("fill")) {
                    delete css["background-color"];
                }
            }
        }
        return css;
    }

    styleAttribute(css) {
        const text = Object.entries(css)
            .map(([property, value]) => `${property}:${value}`)
            .join(";");
        return text ? ` style="${escapeHtml(text)}"` : "";
    }

    children(node) {
        return [...node.childNodes].map((child) => this.html(child)).join("");
    }

    html(node) {
        if (node.nodeType === Node.TEXT_NODE) {
            return escapeHtml(node.data);
        }
        if (node.nodeType !== Node.ELEMENT_NODE) {
            return "";
        }
        const style = (family) => this.styleAttribute(this.css(family, attribute(node, "style-name")));
        switch (node.localName) {
            case "h": {
                const level = Math.min(Math.max(Number(attribute(node, "outline-level")) || 1, 1), 6);
                return `<h${level}${style("paragraph")}>${this.children(node)}</h${level}>`;
            }
            case "p":
                return `<p${style("paragraph")}>${this.children(node) || "<br>"}</p>`;
            case "span":
                return `<span${style("text")}>${this.children(node)}</span>`;
            case "a":
                return `<a href="${escapeHtml(attribute(node, "href"))}">${this.children(node)}</a>`;
            case "s":
                return "&nbsp;".repeat(Math.min(Number(attribute(node, "c")) || 1, 200));
            case "tab":
                return "&emsp;";
            case "line-break":
                return "<br>";
            case "list":
                return `<ul>${this.children(node)}</ul>`;
            case "list-item":
            case "list-header":
                return `<li>${this.children(node)}</li>`;
            case "table":
                return `<table>${this.children(node)}</table>`;
            case "table-row":
                return `<tr>${this.children(node)}</tr>`;
            case "table-cell": {
                const columns = Math.min(Number(attribute(node, "number-columns-spanned")) || 1, 1000);
                const rows = Math.min(Number(attribute(node, "number-rows-spanned")) || 1, 1000);
                return `<td colspan="${columns}" rowspan="${rows}"${style("table-cell")}>${this.children(node)}</td>`;
            }
            case "image": {
                const source = this.images[attribute(node, "href").replace(/^\.[/]/, "")];
                return source ? `<img src="${source}" alt="" style="max-width:100%">` : "";
            }
            case "frame": {
                const image = [...node.children].find(
                    (child) =>
                        child.localName === "image" && this.images[attribute(child, "href").replace(/^\.[/]/, "")]
                );
                const width = Math.round(toPixels(attribute(node, "width")));
                const content = image ? this.html(image) : this.children(node);
                return `<span style="display:inline-block;max-width:100%${width ? `;width:${width}px` : ""}">${content}</span>`;
            }
            case "note":
                return `<sup>[${escapeHtml(node.textContent.trim())}]</sup>`;
            case "tracked-changes":
            case "sequence-decls":
            case "forms":
            case "annotation":
            case "notes":
            case "table-column":
            case "covered-table-cell":
                return "";
            default:
                return this.children(node);
        }
    }

    slides() {
        const pages = [...this.content.getElementsByTagNameNS("*", "page")];
        const layout = this.master?.getElementsByTagNameNS("*", "page-layout-properties")[0];
        const sizes = [...(this.master?.getElementsByTagNameNS("*", "page-layout-properties") || [])]
            .map((item) => ({
                width: toPixels(attribute(item, "page-width")),
                height: toPixels(attribute(item, "page-height")),
                landscape: attribute(item, "print-orientation") === "landscape",
            }))
            .filter((size) => size.width && size.height);
        const size = sizes.find((item) => item.landscape) ||
            (layout && sizes[0]) || { width: SLIDE_WIDTH, height: 540 };
        const scale = SLIDE_WIDTH / size.width;
        const place = (node) => {
            const box = ["x", "y", "width", "height"].map((name) => toPixels(attribute(node, name)));
            return `position:absolute;left:${box[0]}px;top:${box[1]}px;width:${box[2]}px;min-height:${box[3]}px;box-sizing:border-box;padding:4px 8px;`;
        };
        const shape = (node) => {
            if (node.localName === "g") {
                return [...node.children].map(shape).join("");
            }
            if (!["frame", "custom-shape", "rect", "ellipse"].includes(node.localName)) {
                return "";
            }
            const family = attribute(node, "class") ? "presentation" : "graphic";
            const css = this.css(family, attribute(node, "style-name"));
            const look = Object.entries(css)
                .filter(([property]) => !property.startsWith("margin"))
                .map(([property, value]) => `${property}:${value}`)
                .join(";");
            const image = node.localName === "frame" && [...node.children].find((child) => child.localName === "image");
            const content = image ? this.html(image) : this.children(node);
            return `<div style="${escapeHtml(place(node) + look)}">${content}</div>`;
        };
        return pages.map((page) => {
            const css = this.css("drawing-page", attribute(page, "style-name"));
            const background = css["background-color"] ? `background-color:${css["background-color"]};` : "";
            const shapes = [...page.children].map(shape).join("");
            return (
                `<div class="om-slide" style="width:${SLIDE_WIDTH}px;height:${Math.round(size.height * scale)}px">` +
                `<div style="${escapeHtml(background)}position:relative;width:${size.width}px;height:${size.height}px;` +
                `transform:scale(${scale});transform-origin:0 0;font-size:18pt;line-height:1.2">${shapes}</div></div>`
            );
        });
    }
}

export async function renderOpenDocument({ buffer, extension }) {
    const zip = await openZip(buffer);
    checkZipSize(zip);
    const document = new OpenDocument(zip);
    await document.load();
    if (["odp", "otp"].includes(extension)) {
        return { views: [htmlView(slidesHtml(document.slides()))] };
    }
    const body = document.content.getElementsByTagNameNS("*", "body")[0];
    return { views: [htmlView(`<div class="om-page">${body ? document.children(body) : ""}</div>`)] };
}
