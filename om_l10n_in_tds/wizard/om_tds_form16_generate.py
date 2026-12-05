from odoo import fields, models

from ..models.tds_return import QUARTERS


class OmL10nInTdsForm16Generate(models.TransientModel):
    _name = 'om.l10n.in.tds.form16.generate'
    _description = 'Create the Certificates to Track for a Quarter'

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    year_start = fields.Integer(string='Financial Year', required=True,
                                default=lambda self: self.env['om.l10n.in.tds.return']._default_year_start())
    quarter = fields.Selection([(q, q) for q in QUARTERS], required=True, default='Q1')
    direction = fields.Selection([
        ('received', 'To receive from customers / vendors'),
        ('issued', 'To issue to vendors / customers'),
    ], required=True, default='received')
    form_type = fields.Selection([('16a', 'Form 16A (TDS)'), ('27d', 'Form 27D (TCS)')], required=True,
                                 default='16a')

    def action_generate(self):
        self.ensure_one()
        records = self.env['om.l10n.in.tds.form16']._generate(
            self.company_id, self.year_start, self.quarter, self.direction, self.form_type)
        action = self.env['ir.actions.act_window']._for_xml_id('om_l10n_in_tds.action_om_tds_form16')
        action['domain'] = [('company_id', '=', self.company_id.id), ('year_start', '=', self.year_start),
                            ('quarter', '=', self.quarter), ('direction', '=', self.direction),
                            ('form_type', '=', self.form_type)]
        action['context'] = {'created_count': len(records)}
        return action
