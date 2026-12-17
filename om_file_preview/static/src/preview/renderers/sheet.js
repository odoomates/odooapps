import { _t } from "@web/core/l10n/translation";
import { decodeText, escapeHtml, isCompoundFile, loadSheetLib, passwordError, PreviewError } from "../utils";

const ROWS = 1000;
const COLUMNS = 200;

const toArgb = (color) => (/^[0-9a-f]{6}$/i.test(color || "") ? `#${color}` : "");

function renderTable(XLSX, sheet, maxRow) {
    const range = XLSX.utils.decode_range(sheet["!ref"]);
    const lastRow = Math.min(range.e.r, maxRow - 1);
    const lastColumn = Math.min(range.e.c, COLUMNS - 1);
    const merges = new Map();
    const covered = new Set();
    for (const { s, e } of sheet["!merges"] || []) {
        if (s.r > lastRow || s.c > lastColumn) {
            continue;
        }
        const end = { r: Math.min(e.r, lastRow), c: Math.min(e.c, lastColumn) };
        merges.set(`${s.r},${s.c}`, { rows: end.r - s.r + 1, columns: end.c - s.c + 1 });
        for (let r = s.r; r <= end.r; r++) {
            for (let c = s.c; c <= end.c; c++) {
                if (r !== s.r || c !== s.c) {
                    covered.add(`${r},${c}`);
                }
            }
        }
    }
    const widths = sheet["!cols"] || [];
    const html = ['<table class="om-sheet"><thead><tr><th></th>'];
    for (let c = 0; c <= lastColumn; c++) {
        const width = Math.min(widths[c]?.wpx || 0, 420);
        html.push(`<th style="min-width:${Math.round(Math.max(width, 56))}px">${XLSX.utils.encode_col(c)}</th>`);
    }
    html.push("</tr></thead><tbody>");
    for (let r = 0; r <= lastRow; r++) {
        if (sheet["!rows"]?.[r]?.hidden) {
            continue;
        }
        const cells = sheet["!data"]?.[r] || [];
        html.push(`<tr><th>${r + 1}</th>`);
        for (let c = 0; c <= lastColumn; c++) {
            if (covered.has(`${r},${c}`)) {
                continue;
            }
            const cell = cells[c];
            const merge = merges.get(`${r},${c}`);
            const attributes = merge ? ` colspan="${merge.columns}" rowspan="${merge.rows}"` : "";
            if (!cell) {
                html.push(`<td${attributes}></td>`);
                continue;
            }
            const text = cell.w ?? (cell.v === undefined ? "" : String(cell.v));
            const background = cell.s?.patternType === "solid" ? toArgb(cell.s.fgColor?.rgb) : "";
            const type = cell.t === "n" ? "n" : "";
            const title = text.length > 40 ? escapeHtml(text) : "";
            html.push(
                `<td${attributes} class="${type}" style="background:${background}" title="${title}">${escapeHtml(text)}</td>`
            );
        }
        html.push("</tr>");
    }
    html.push("</tbody></table>");
    return html.join("");
}

export async function renderSheet({ buffer, extension }) {
    const XLSX = await loadSheetLib();
    const isText = ["csv", "tsv"].includes(extension);
    if (isCompoundFile(buffer) && /^(xls[xmb]|xlt[xm]|ods|ots)$/.test(extension)) {
        throw passwordError();
    }
    let workbook;
    try {
        workbook = isText
            ? // as they are written: no date or number made of a reference
              XLSX.read(decodeText(buffer), { type: "string", raw: true, dense: true })
            : XLSX.read(new Uint8Array(buffer), { type: "array", cellStyles: true, dense: true });
    } catch (error) {
        throw /password|encrypt/i.test(error.message) ? passwordError() : error;
    }
    const views = [];
    workbook.SheetNames.forEach((name, index) => {
        const sheet = workbook.Sheets[name];
        if (workbook.Workbook?.Sheets?.[index]?.Hidden || sheet["!type"] === "chart") {
            return;
        }
        const rows = sheet["!ref"] ? XLSX.utils.decode_range(sheet["!ref"]).e.r + 1 : 0;
        const view = {
            name: isText ? "" : name,
            limit: ROWS,
            total: rows,
            render(doc) {
                doc.body.innerHTML = rows
                    ? renderTable(XLSX, sheet, view.limit)
                    : `<div class="om-page">${escapeHtml(_t("This sheet is empty."))}</div>`;
            },
            more() {
                view.limit *= 5;
            },
        };
        views.push(view);
    });
    if (!views.length) {
        throw new PreviewError(_t("There is nothing to show in this file."));
    }
    return { views };
}
