from odoo import api, fields, models


class OmIntrastatTransaction(models.Model):
    _name = 'om.intrastat.transaction'
    _description = 'Intrastat Nature of Transaction'
    _order = 'code'
    _rec_names_search = ['code', 'name']

    code = fields.Char(required=True, index=True, help="Two digits: the first is column A, the second column B.")
    name = fields.Char(string='Description', required=True, translate=True)
    active = fields.Boolean(default=True)

    _code_unique = models.Constraint('UNIQUE(code)', "This nature of transaction already exists.")

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for record in self:
            record.display_name = f'{record.code} {record.name}'
