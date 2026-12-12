from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_fr_intrastat_approval = fields.Char(related='company_id.om_fr_intrastat_approval', readonly=False)
    om_fr_intrastat_declarant = fields.Selection(related='company_id.om_fr_intrastat_declarant', readonly=False)
    om_fr_intrastat_agent_id = fields.Many2one(related='company_id.om_fr_intrastat_agent_id', readonly=False)
    om_fr_eori = fields.Char(related='company_id.om_fr_eori', readonly=False)
    om_fr_siret = fields.Char(related='company_id.l10n_fr_siret', readonly=False, string='SIRET')
