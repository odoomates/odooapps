import { loadLib, loadZipLib, openZip, checkZipSize } from "../utils";

/** Word names the rows a table style changes; other programs leave it to the reader. */
function markTableRows(doc) {
    for (const table of doc.querySelectorAll("table[class]")) {
        const rows = [...table.rows];
        if (rows.some((row) => row.className)) {
            continue;
        }
        const has = (name) => table.classList.contains(name);
        const header = has("first-row") ? 1 : 0;
        rows.forEach((row, index) => {
            if (header && index === 0) {
                row.classList.add("first-row");
            } else if (has("last-row") && index === rows.length - 1) {
                row.classList.add("last-row");
            } else if (!has("no-hband")) {
                row.classList.add((index - header) % 2 ? "even-row" : "odd-row");
            }
            if (has("first-col")) {
                row.cells[0]?.classList.add("first-col");
            }
        });
    }
}

export async function renderWord({ buffer }) {
    checkZipSize(await openZip(buffer));
    await loadZipLib();
    const docx = await loadLib("docx-preview/docx-preview.min.js", "docx");
    return {
        views: [
            {
                name: "",
                async render(doc) {
                    // the container is emptied first
                    const styles = doc.createElement("div");
                    doc.head.append(styles);
                    await docx.renderAsync(buffer, doc.body, styles, {
                        className: "docx",
                        breakPages: true,
                        ignoreLastRenderedPageBreak: false,
                        renderAltChunks: false,
                        renderComments: false,
                        useBase64URL: true,
                    });
                    for (const style of styles.querySelectorAll("style")) {
                        // the bullets of the Symbol font, not installed everywhere
                        style.textContent = style.textContent.replace(/[\uf0b7\uf0a7]/g, "\u2022");
                    }
                    markTableRows(doc);
                },
            },
        ],
    };
}
