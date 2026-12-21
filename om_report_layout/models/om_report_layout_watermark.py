import logging
import re

from odoo import api, fields, models

from .om_report_layout_rule import eval_domain

_logger = logging.getLogger(__name__)


class OmReportLayoutWatermark(models.Model):
    _name = 'om.report.layout.watermark'
    _description = 'Report Layout Watermark'
    _order = 'sequence, id'

    sequence = fields.Integer(default=10)
    layout_id = fields.Many2one('om.report.layout', required=True, ondelete='cascade', index=True)
    text = fields.Char(required=True, translate=True, help='e.g. DRAFT, PAID, COPY')
    model_id = fields.Many2one(
        'ir.model', 'Document type', ondelete='cascade',
        help='Only documents of this type. Empty: every document.')
    model_name = fields.Char(related='model_id.model')
    domain = fields.Char('Condition', help='Only the documents matching this condition.')
    color = fields.Char(default='#d9534f')
    opacity = fields.Float(default=0.15, help='From 0 (invisible) to 1.')
    angle = fields.Integer(default=45, help='In degrees.')
    size = fields.Integer('Font size', default=90, help='In points.')

    _sql_constraints = [
        ('check_opacity', 'CHECK(opacity >= 0 AND opacity <= 1)', 'The opacity is between 0 and 1.'),
    ]

    def _om_matches(self, record):
        self.ensure_one()
        if self.model_id:
            if record is None or record._name != self.model_name:
                return False
        if not self.domain or self.domain.strip() == '[]':
            return True
        if record is None or not self.model_id:
            return False
        try:
            return bool(record.sudo().filtered_domain(eval_domain(self.env, self.domain)))
        except Exception:  # a broken condition never breaks the print
            _logger.info('Watermark %s: condition could not be checked', self.id, exc_info=True)
            return False

    def _om_color_rgb(self):
        color = (self.color or '').lstrip('#')
        if len(color) == 3:
            color = ''.join(c * 2 for c in color)
        if not re.fullmatch(r'[0-9a-fA-F]{6}', color):
            color = 'd9534f'
        return tuple(int(color[i:i + 2], 16) / 255 for i in (0, 2, 4))

    def _om_stamp_values(self):
        self.ensure_one()
        return {
            'text': self.text or '',
            'rgb': self._om_color_rgb(),
            'opacity': min(max(self.opacity, 0), 1),
            'angle': self.angle or 0,
            'size': self.size or 90,
        }

    def _om_preview_style(self):
        r, g, b = (round(c * 255) for c in self._om_color_rgb())
        return (f'position: absolute; top: 40%; left: 0; right: 0; text-align: center; z-index: 10; '
                f'pointer-events: none; font-size: {self.size or 90}pt; font-weight: bold; '
                f'color: rgba({r}, {g}, {b}, {min(max(self.opacity, 0), 1)}); '
                f'transform: rotate(-{self.angle or 0}deg); white-space: nowrap')

    def _om_export_data(self):
        self.ensure_one()
        return {
            'sequence': self.sequence, 'text': self.text, 'model': self.model_name or False,
            'domain': self.domain or False, 'color': self.color, 'opacity': self.opacity,
            'angle': self.angle, 'size': self.size,
        }

    @api.model
    def _om_import_values(self, data):
        if not isinstance(data, dict) or not data.get('text'):
            return False
        model = data.get('model') and self.env['ir.model']._get(data['model'])
        if data.get('model') and not model:
            return False
        return {
            'sequence': data.get('sequence') or 10,
            'text': data['text'],
            'model_id': model.id if model else False,
            'domain': data.get('domain') or False,
            'color': data.get('color') or '#d9534f',
            'opacity': data.get('opacity', 0.15),
            'angle': data.get('angle', 45),
            'size': data.get('size') or 90,
        }
