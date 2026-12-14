"""Code 128 (set B) barcode as an SVG data URI.

Self-contained so the receipt barcode does not depend on the PNG renderer of reportlab, and so that the
backend and the point of sale (static/src/app/code128.js) draw exactly the same barcode.
"""
import base64

# bar/space widths of the 107 Code 128 symbols (106 is the stop pattern)
WIDTHS = (
    '212222 222122 222221 121223 121322 131222 122213 122312 132212 221213 221312 231212 112232 '
    '122132 122231 113222 123122 123221 223211 221132 221231 213212 223112 312131 311222 321122 '
    '321221 312212 322112 322211 212123 212321 232121 111323 131123 131321 112313 132113 132311 '
    '211313 231113 231311 112133 112331 132131 113123 113321 133121 313121 211331 231131 213113 '
    '213311 213131 311123 311321 331121 312113 312311 332111 314111 221411 431111 111224 111422 '
    '121124 121421 141122 141221 112214 112412 122114 122411 142112 142211 241211 221114 413111 '
    '241112 134111 111242 121142 121241 114212 124112 124211 411212 421112 421211 212141 214121 '
    '412121 111143 111341 131141 114113 114311 411113 411311 113141 114131 311141 411131 211412 '
    '211214 211232 2331112'
).split()


def code128_svg_data_uri(value, module=2, height=60):
    """Return a data URI of the barcode of value, or False when it cannot be encoded in set B."""
    if not value or any(not 32 <= ord(char) <= 126 for char in value):
        return False
    codes = [104] + [ord(char) - 32 for char in value]
    checksum = (104 + sum(code * position for position, code in enumerate(codes[1:], start=1))) % 103
    codes += [checksum, 106]
    x = 10 * module
    bars = []
    for code in codes:
        for index, width in enumerate(WIDTHS[code]):
            width = int(width) * module
            if index % 2 == 0:
                bars.append(f'<rect x="{x}" y="0" width="{width}" height="{height}"/>')
            x += width
    total = x + 10 * module
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total}" height="{height}" viewBox="0 0 {total} {height}">'
        f'<rect width="{total}" height="{height}" fill="#ffffff"/><g fill="#000000">{"".join(bars)}</g></svg>'
    )
    return 'data:image/svg+xml;base64,' + base64.b64encode(svg.encode()).decode()
