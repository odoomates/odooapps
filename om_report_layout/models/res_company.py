from odoo import api, fields, models

from .designs import DEFAULT_DESIGN

DESIGNED_VIEW = 'om_report_layout.external_layout_designed'


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_report_layout_id = fields.Many2one(
        'om.report.layout', 'Default report layout', domain="[('company_id', '=', id)]", ondelete='set null',
        help='Header and footer of the documents when the company prints with the designed layout.')
    om_report_layout_previous_id = fields.Many2one(
        'ir.ui.view', 'Layout before the designed one', ondelete='set null',
        help='Odoo layout the company printed with before choosing the designed layout: it gets it back '
             'when the Report Layout Designer is uninstalled.')

    def _om_uses_designed_layout(self):
        self.ensure_one()
        return self.external_report_layout_id.key == DESIGNED_VIEW

    @api.model_create_multi
    def create(self, vals_list):
        companies = super().create(vals_list)
        companies._om_ensure_default_layout()
        return companies

    def write(self, vals):
        if vals.get('external_report_layout_id'):
            view = self.env['ir.ui.view'].browse(vals['external_report_layout_id'])
            if view.key == DESIGNED_VIEW:
                for company in self:
                    previous = company.external_report_layout_id
                    if previous and previous.key != DESIGNED_VIEW:
                        company.om_report_layout_previous_id = previous
        res = super().write(vals)
        if 'external_report_layout_id' in vals:
            self._om_ensure_default_layout()
        return res

    def _om_ensure_default_layout(self):
        """A company choosing the designed layout without a layout gets one, from the Classic design."""
        for company in self.sudo():
            if company._om_uses_designed_layout() and not company.om_report_layout_id:
                layout = self.env['om.report.layout'].sudo().search([('company_id', '=', company.id)], limit=1)
                if not layout:
                    layout = layout._om_create_from_design(
                        DEFAULT_DESIGN, name=self.env._('Designed layout'), company=company)
                company.om_report_layout_id = layout
