/** @odoo-module **/

/**
 * Code 128 (set B) barcode as an SVG data URI.
 * Mirror of models/code128.py: the backend and the point of sale draw the same barcode.
 */
const WIDTHS = (
    "212222 222122 222221 121223 121322 131222 122213 122312 132212 221213 221312 231212 " +
    "112232 122132 122231 113222 123122 123221 223211 221132 221231 213212 223112 312131 " +
    "311222 321122 321221 312212 322112 322211 212123 212321 232121 111323 131123 131321 " +
    "112313 132113 132311 211313 231113 231311 112133 112331 132131 113123 113321 133121 " +
    "313121 211331 231131 213113 213311 213131 311123 311321 331121 312113 312311 332111 " +
    "314111 221411 431111 111224 111422 121124 121421 141122 141221 112214 112412 122114 " +
    "122411 142112 142211 241211 221114 413111 241112 134111 111242 121142 121241 114212 " +
    "124112 124211 411212 421112 421211 212141 214121 412121 111143 111341 131141 114113 " +
    "114311 411113 411311 113141 114131 311141 411131 211412 211214 211232 2331112"
).split(" ");

export function code128SvgDataUri(value, module = 2, height = 60) {
    if (!value || [...value].some((char) => char.charCodeAt(0) < 32 || char.charCodeAt(0) > 126)) {
        return false;
    }
    const codes = [104, ...[...value].map((char) => char.charCodeAt(0) - 32)];
    let checksum = 104;
    codes.slice(1).forEach((code, index) => (checksum += code * (index + 1)));
    codes.push(checksum % 103, 106);
    let x = 10 * module;
    const bars = [];
    for (const code of codes) {
        [...WIDTHS[code]].forEach((digit, index) => {
            const width = Number(digit) * module;
            if (index % 2 === 0) {
                bars.push(`<rect x="${x}" y="0" width="${width}" height="${height}"/>`);
            }
            x += width;
        });
    }
    const total = x + 10 * module;
    const svg =
        `<svg xmlns="http://www.w3.org/2000/svg" width="${total}" height="${height}" viewBox="0 0 ${total} ${height}">` +
        `<rect width="${total}" height="${height}" fill="#ffffff"/><g fill="#000000">${bars.join("")}</g></svg>`;
    return "data:image/svg+xml;base64," + btoa(svg);
}
