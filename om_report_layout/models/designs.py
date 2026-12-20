"""Ready-made designs of the gallery: one JSON file per design in data/designs, images next to them.

A design file holds a name, a description, tags and the values of the layout fields. Only the
fields of a layout that a design may set are kept; an unknown key or a wrong value is left out
with a log line. Designs are never stored as records: a layout is created from their values.
"""

import base64
import copy
import json
import logging
import os
import re

from odoo.tools import file_open, file_path

_logger = logging.getLogger(__name__)

DESIGN_DIR = 'om_report_layout/data/designs'
DEFAULT_DESIGN = 'classic'
KEY_RE = re.compile(r'^[a-z0-9_]+$')
IMAGE_RE = re.compile(r'^img/[a-z0-9_]+\.(png|jpg|jpeg)$')
COLOR_RE = re.compile(r'^#[0-9a-fA-F]{3,8}$')
# the fields a design may set (the layout fields of the export, without the PDF background)
DESIGN_FIELDS = {
    'header_mode', 'header_height', 'header_image', 'header_image_fit', 'header_image_align',
    'header_html_left', 'header_html_center', 'header_html_right', 'header_border',
    'footer_mode', 'footer_height', 'footer_image', 'footer_image_fit', 'footer_image_align',
    'footer_html_left', 'footer_html_center', 'footer_html_right', 'footer_border',
    'first_page_header', 'first_header_image', 'first_header_html',
    'first_page_footer', 'first_footer_image', 'first_footer_html', 'last_page_html',
    'page_number', 'page_number_format', 'page_number_text', 'page_number_position', 'page_number_first',
    'background_type', 'background_image', 'background_pages',
    'margin_left', 'margin_right', 'header_gap', 'footer_gap', 'paper_format', 'orientation',
    'font_size', 'font_family', 'text_color', 'header_text_color', 'footer_text_color',
    'header_bg_color', 'footer_bg_color', 'line_color', 'line_width',
    'accent_color', 'accent_bar', 'accent_width', 'body_font', 'body_primary_color', 'body_secondary_color',
    'table_style', 'apply_internal',
}


def _check_value(field, value):
    """The value to keep for a layout field, or raise ValueError."""
    ftype = field.type
    if ftype == 'selection':
        if value not in [key for key, _label in field.selection]:
            raise ValueError(f'unknown choice {value!r}')
        return value
    if ftype == 'boolean':
        if not isinstance(value, bool):
            raise ValueError('true or false expected')
        return value
    if ftype in ('integer', 'float'):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
            raise ValueError('a positive number expected')
        return int(value) if ftype == 'integer' else float(value)
    if ftype in ('image', 'binary'):
        if not isinstance(value, str) or not IMAGE_RE.match(value):
            raise ValueError('an image path like img/name.png expected')
        with file_open(f'{DESIGN_DIR}/{value}', 'rb', filter_ext=('.png', '.jpg', '.jpeg')) as f:
            return base64.b64encode(f.read()).decode()
    if ftype in ('char', 'html'):
        if not isinstance(value, str):
            raise ValueError('a text expected')
        if field.name.endswith('_color') and value and not COLOR_RE.match(value):
            raise ValueError('a colour like #1f2d54 expected')
        return value
    raise ValueError(f'field type {ftype} cannot be set by a design')


def _parse(key, data, layout_fields):
    """Design dict from the content of a design file; problems are logged."""
    if not isinstance(data, dict) or not isinstance(data.get('values'), dict) or not data.get('name'):
        _logger.warning('Report layout design %s: a name and values are required, design skipped', key)
        return None
    values = {}
    for name, value in data['values'].items():
        if name not in DESIGN_FIELDS or name not in layout_fields:
            _logger.warning('Report layout design %s: unknown field %s left out', key, name)
            continue
        try:
            values[name] = _check_value(layout_fields[name], value)
        except (ValueError, OSError) as e:
            _logger.warning('Report layout design %s: %s left out (%s)', key, name, e)
    tags = data.get('tags') or []
    return {
        'key': key,
        'name': str(data['name']),
        'description': str(data.get('description') or ''),
        'tags': [str(tag) for tag in tags] if isinstance(tags, list) else [],
        'sequence': data.get('sequence') if isinstance(data.get('sequence'), int) else 100,
        'values': values,
    }


def _read_all(layout_fields):
    folder = file_path(DESIGN_DIR)
    designs = []
    for filename in sorted(os.listdir(folder)):
        key, ext = os.path.splitext(filename)
        if ext != '.json':
            continue
        if not KEY_RE.match(key):
            _logger.warning('Report layout design file %s: name not allowed, skipped', filename)
            continue
        try:
            with file_open(f'{DESIGN_DIR}/{filename}', 'r', filter_ext=('.json',)) as f:
                data = json.load(f)
        except (ValueError, OSError):
            _logger.warning('Report layout design file %s cannot be read, skipped', filename, exc_info=True)
            continue
        design = _parse(key, data, layout_fields)
        if design:
            designs.append(design)
    designs.sort(key=lambda d: (d['sequence'], d['name']))
    return designs


_CACHE = {}


def load_designs(model):
    """All the designs of the module, as a list of dicts (key, name, description, tags, values).
    The files are read once per process."""
    if 'designs' not in _CACHE:
        _CACHE['designs'] = _read_all(model._fields)
    return copy.deepcopy(_CACHE['designs'])


def design_mtime(key):
    """Modification time of a design file (0 when it cannot be read)."""
    if not KEY_RE.match(key or ''):
        return 0
    try:
        return os.path.getmtime(file_path(f'{DESIGN_DIR}/{key}.json'))
    except (OSError, ValueError):
        return 0


def design_values(model, key):
    """Field values of a design, or None when there is no such design."""
    for design in load_designs(model):
        if design['key'] == key:
            return design['values']
    return None
