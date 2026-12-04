import re

from odoo import api, fields, models
from odoo.exceptions import ValidationError

CN8 = re.compile(r'^\d{8}$')


class OmIntrastatCode(models.Model):
    _name = 'om.intrastat.code'
    _description = 'Intrastat Commodity Code'
    _order = 'code'
    _rec_names_search = ['code', 'name']

    code = fields.Char(
        required=True, index=True,
        help="Eight digits of the Combined Nomenclature (CN8), without spaces or dots.")
    name = fields.Char(string='Description', translate=True)
    supplementary_unit = fields.Char(
        help="Supplementary unit of the code in the nomenclature (e.g. p/st, l, m2). Empty when the code has "
             "none: then only the net mass is declared.")
    active = fields.Boolean(default=True)

    _code_unique = models.Constraint('UNIQUE(code)', "This commodity code already exists.")

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for record in self:
            record.display_name = f'{record.code} {record.name}' if record.name else record.code

    @api.model
    def _normalize_code(self, code):
        return re.sub(r'[\s.]', '', code or '')

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if 'code' in vals:
                vals['code'] = self._normalize_code(vals['code'])
        return super().create(vals_list)

    def write(self, vals):
        if 'code' in vals:
            vals['code'] = self._normalize_code(vals['code'])
        return super().write(vals)

    @api.constrains('code')
    def _check_code(self):
        for record in self:
            if not CN8.match(record.code or ''):
                raise ValidationError(self.env._(
                    "The commodity code %(code)s must have 8 digits (Combined Nomenclature).", code=record.code))
