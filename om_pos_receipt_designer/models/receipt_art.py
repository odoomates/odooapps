"""Icons, ornaments and edge decorations of the receipt designer.

All of them are simple shapes drawn here as SVG (no third-party art) and returned as data URIs, so the
receipt renders the same on the screen, in the browser print, in the image sent to receipt printers,
in the emailed receipt and in the backend download.
"""
import base64

ICONS = {
    'bag': '<path d="M5 8h14l-1.2 12.5H6.2L5 8z"/><path d="M9 10V6.5a3 3 0 0 1 6 0V10"/>',
    'cart': '<path d="M2.5 4h2.6l2.4 11h10.3l2.2-8H6.2"/><circle cx="9.5" cy="19" r="1.4"/>'
            '<circle cx="16.5" cy="19" r="1.4"/><path d="M9 11h9"/>',
    'cutlery': '<path d="M7 3v6a2 2 0 0 0 4 0V3"/><path d="M9 3v18"/><path d="M17 21V3c-2.2 1.6-3 4.8-3 8h3"/>',
    'cup': '<path d="M4 10h12v4a5 5 0 0 1-5 5H9a5 5 0 0 1-5-5v-4z"/><path d="M16 11h1.5a2.5 2.5 0 0 1 0 5H16"/>'
           '<path d="M8 3.5c-1 1 1 2 0 3.5M12 3.5c-1 1 1 2 0 3.5"/><path d="M3 21h14"/>',
    'hanger': '<path d="M10 6a2 2 0 1 1 2.6 1.9c-.4.1-.6.5-.6.9V10"/><path d="M12 10l-9 7.5h18z"/>',
    'cloche': '<path d="M3 17h18"/><path d="M5 17a7 7 0 0 1 14 0"/><path d="M12 10V8"/><path d="M10.5 8h3"/>'
              '<path d="M2 20h20"/>',
    'star': '<path d="M12 3l2.7 5.8 6.3.7-4.7 4.3 1.3 6.2L12 16.9 6.4 20l1.3-6.2L3 9.5l6.3-.7z" fill="{color}"/>',
    'lotus': '<path d="M12 19c-2.6-2.6-2.6-8 0-12 2.6 4 2.6 9.4 0 12z"/>'
             '<path d="M12 19c-3.8 0-7.5-2.7-8.5-7.5 3.8 0 6.6 2.7 8.5 7.5z"/>'
             '<path d="M12 19c3.8 0 7.5-2.7 8.5-7.5-3.8 0-6.6 2.7-8.5 7.5z"/><path d="M5 21h14"/>',
    'leaf': '<path d="M5 19C5 10 11 5 20 5c0 9-6 14-15 14z"/><path d="M5 19l9-9"/>',
    'heart': '<path d="M12 20s-7.5-4.6-7.5-10.2A4.2 4.2 0 0 1 12 7.4a4.2 4.2 0 0 1 7.5 2.4C19.5 15.4 12 20 12 20z" '
             'fill="{color}"/>',
    'smile': '<circle cx="12" cy="12" r="8.5"/><path d="M8.5 14c.9 1.4 2.1 2 3.5 2s2.6-.6 3.5-2"/>'
             '<circle cx="9.2" cy="10" r=".6" fill="{color}"/><circle cx="14.8" cy="10" r=".6" fill="{color}"/>',
    'diamond': '<path d="M7 4h10l4 5-9 11L3 9z"/><path d="M3 9h18M9 4l3 16 3-16"/>',
    'monogram': '<path d="M3 19L8 5l4 9 4-9 5 14"/>',
    'card': '<rect x="3" y="6" width="18" height="12" rx="2"/><path d="M3 10h18M6 15h4"/>',
}
ICON_CHOICES = [
    ('none', 'None'), ('bag', 'Shopping bag'), ('cart', 'Cart'), ('cutlery', 'Cutlery'), ('cup', 'Cup'),
    ('hanger', 'Hanger'), ('cloche', 'Cloche'), ('star', 'Star'), ('lotus', 'Lotus'), ('leaf', 'Leaf'),
    ('heart', 'Heart'), ('smile', 'Smile'), ('diamond', 'Diamond'), ('monogram', 'Monogram'),
]


def data_uri(svg):
    return 'data:image/svg+xml;base64,' + base64.b64encode(svg.encode()).decode()


def icon_uri(name, color='#000000', circle=False):
    if not name or name not in ICONS:
        return False
    body = ICONS[name].replace('{color}', color)
    if circle:
        body = body.replace(f'fill="{color}"', 'fill="#ffffff"')
        return data_uri(
            '<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="-6 -6 36 36">'
            f'<circle cx="12" cy="12" r="17" fill="{color}"/>'
            '<g fill="none" stroke="#ffffff" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
            f'{body}</g></svg>')
    return data_uri(
        '<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 24 24">'
        f'<g fill="none" stroke="{color}" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round">'
        f'{body}</g></svg>')


def contactless_uri(color='#000000'):
    return data_uri(
        '<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 24 24">'
        f'<g fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round">'
        '<path d="M7 8.5c1 2.2 1 4.8 0 7"/><path d="M11 6.5c1.6 3.4 1.6 7.6 0 11"/>'
        '<path d="M15 4.5c2.2 4.6 2.2 10.4 0 15"/></g></svg>')


def _svg(width, height, body, stretch=True):
    ratio = ' preserveAspectRatio="none"' if stretch else ''
    return data_uri(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}"{ratio}>{body}</svg>')


def _leaf(x, y, angle, size, color):
    return (f'<g transform="translate({x} {y}) rotate({angle}) scale({size})">'
            f'<path d="M0 0 C6 -10 18 -12 26 -4 C18 4 6 4 0 0Z" fill="{color}"/>'
            f'<path d="M0 0 L22 -4" stroke="#ffffff" stroke-width="0.8" opacity="0.6"/></g>')


def sprig_uri(color, flip=False):
    leaves = ''.join(_leaf(x, y, a, 0.8, color) for x, y, a in ((30, 30, -40), (52, 25, -30), (74, 20, -20)))
    leaves += ''.join(_leaf(x, y, a, 0.8, color) for x, y, a in ((40, 30, 20), (62, 24, 25), (84, 18, 30)))
    transform = ' transform="translate(120 0) scale(-1 1)"' if flip else ''
    return _svg(120, 44, f'<g{transform}><path d="M6 38 C40 32 80 24 114 10" fill="none" stroke="{color}" '
                         f'stroke-width="2"/>{leaves}</g>', stretch=False)


def blossom_uri(color):
    petals = ''.join(
        f'<ellipse cx="24" cy="13" rx="7" ry="10" fill="{color}" opacity="0.85" transform="rotate({a} 24 24)"/>'
        for a in range(0, 360, 72))
    return _svg(48, 48, petals + '<circle cx="24" cy="24" r="4" fill="#ffffff"/>', stretch=False)


def maple_uri(color):
    return _svg(48, 48, (
        f'<path fill="{color}" d="M24 3l3.5 7 4-2-1.2 9 6.2-6.2 1.3 4 6-1.3-2.5 7 3 1.6-10 8 1.3 3.8-8.5-1.5'
        'V44h-2.2V32.4L16.4 34l1.3-3.8-10-8 3-1.6-2.5-7 6 1.3 1.3-4 6.2 6.2-1.2-9 4 2z"/>'), stretch=False)


def tower_uri(color):
    return _svg(60, 120, (
        f'<g fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round">'
        '<path d="M30 4v10"/><path d="M26 14h8l2 26h-12z"/><path d="M22 40h16l4 22H18z"/>'
        '<path d="M18 62h24"/><path d="M14 66h32"/><path d="M16 66 6 116h14c2-14 6-22 10-22s8 8 10 22h14L44 66"/>'
        '<path d="M24 20l8 8M36 20l-8 8M22 46l14 12M38 46 24 58"/><path d="M4 116h52"/></g>'), stretch=False)


def domes_uri(color):
    """A generic skyline of domes, arches and minarets."""
    body = (
        f'<g fill="{color}">'
        '<path d="M20 80V52h4v-6c0-6 6-10 6-14 0 4 6 8 6 14v6h4v28z"/>'
        '<path d="M60 80V50c0-14 22-22 30-34 8 12 30 20 30 34v30z"/><rect x="88" y="6" width="4" height="12"/>'
        '<path d="M140 80V40h6v-8l4-6 4 6v8h6v40z"/>'
        '<path d="M176 80V58c0-8 12-12 16-20 4 8 16 12 16 20v22z"/>'
        '<path d="M224 80V44c0-10 16-16 22-26 6 10 22 16 22 26v36z"/><rect x="244" y="10" width="4" height="10"/>'
        '<path d="M286 80V40h6v-8l4-6 4 6v8h6v40z"/>'
        '<path d="M320 80V56c0-8 14-12 18-22 4 10 18 14 18 22v24z"/>'
        '<path d="M368 80V52h4v-6c0-6 6-10 6-14 0 4 6 8 6 14v6h4v28z"/></g>'
        '<g fill="#ffffff" opacity="0.55">'
        '<path d="M84 80V66a6 6 0 0 1 12 0v14z"/><path d="M240 80V64a6 6 0 0 1 12 0v16z"/>'
        '<path d="M186 80V70a6 6 0 0 1 12 0v10z"/></g>')
    return _svg(400, 80, f'<g opacity="0.8">{body}</g>')


def foliage_uri(color):
    leaves = ''.join(_leaf(x, y, a, s, color) for x, y, a, s in (
        (330, 80, -70, 1.6), (350, 80, -40, 1.8), (360, 78, -100, 1.4), (300, 80, -50, 1.2), (378, 76, -20, 1.5),
        (20, 80, -110, 1.4), (40, 80, -140, 1.3), (6, 78, -80, 1.2)))
    return _svg(400, 80, leaves)


def arches_uri(color):
    arches = ''.join(
        f'<path d="M{x} 22V12c0-5 5-9 8-11 3 2 8 6 8 11v10" fill="none" stroke="{color}" stroke-width="1.6"/>'
        f'<circle cx="{x + 8}" cy="15" r="1.6" fill="{color}"/>' for x in range(4, 396, 20))
    return _svg(400, 26, f'<path d="M0 24H400" stroke="{color}" stroke-width="2"/>{arches}'
                         f'<path d="M0 2H400" stroke="{color}" stroke-width="1"/>')


def decoration_uris(kind, color, color2):
    """(top image, bottom image) of an edge decoration, as data URIs or False."""
    if kind == 'wave':
        return False, _svg(400, 46, f'<path d="M0 30 C110 4 250 50 400 12 L400 46 L0 46Z" fill="{color}" '
                                     f'opacity="0.45"/><path d="M0 38 C120 14 260 52 400 24 L400 46 L0 46Z" '
                                     f'fill="{color}"/>')
    if kind == 'swoosh':
        return (_svg(400, 60, f'<path d="M260 0 L400 0 L400 60 C360 20 320 6 260 0Z" fill="{color}"/>'),
                _svg(400, 60, f'<path d="M0 60 L0 0 C40 40 140 56 400 60Z" fill="{color}" opacity="0.35"/>'
                              f'<path d="M180 60 C300 56 370 36 400 6 L400 60Z" fill="{color}"/>'))
    if kind == 'corner':
        return (_svg(400, 60, f'<path d="M0 0 H400 L370 22 H0Z" fill="{color}"/>'),
                _svg(400, 70, f'<path d="M400 0 C380 40 330 62 250 70 H400Z" fill="{color}"/>'))
    if kind == 'stripes':
        top = ''.join(f'<path d="M{x} 0 h14 l-14 18 h-14z" fill="{color}"/>' for x in range(14, 180, 30))
        bottom = ''.join(f'<path d="M{x} 0 h14 l-14 18 h-14z" fill="{color}"/>' for x in range(234, 400, 30))
        return _svg(400, 18, top), _svg(400, 18, bottom)
    if kind == 'zigzag':
        top = ''.join(f'<path d="M{x} 0 l8 9 l8 -9z" fill="#d6d6d6"/>' for x in range(0, 400, 16))
        bottom = ''.join(f'<path d="M{x} 9 l8 -9 l8 9z" fill="#d6d6d6"/>' for x in range(0, 400, 16))
        return _svg(400, 9, top), _svg(400, 9, bottom)
    if kind == 'flag_swoosh':
        return False, _svg(400, 50, f'<path d="M0 50 V40 C140 46 300 30 400 0 V50Z" fill="{color2}"/>'
                                     f'<path d="M0 50 V46 C150 48 310 34 400 14 V22 C320 40 160 50 0 50Z" '
                                     f'fill="{color}"/>')
    if kind == 'foliage':
        return False, foliage_uri(color)
    if kind == 'domes':
        return False, domes_uri(color2)
    return False, False


def line_uri(color):
    return _svg(120, 10, f'<path d="M4 5H116" stroke="{color}" stroke-width="2"/>', stretch=False)


def header_curve_uri(color):
    """Accent curve under the dark header block."""
    return _svg(400, 30, '<path d="M0 0 L400 0 L400 6 C260 34 120 0 0 22Z" fill="#1f1f1f"/>'
                         f'<path d="M0 22 C120 0 260 34 400 6" fill="none" stroke="{color}" stroke-width="4"/>')
