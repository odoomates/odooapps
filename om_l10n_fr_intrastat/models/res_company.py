from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_fr_intrastat_approval = fields.Char(
        string='DEBWEB2 Approval Number', size=4,
        help="Number given by your customs collection centre (CISD or DNSCE) when it allows you to file DTI+ "
             "XML files on DEBWEB2 (4 letters or digits). It is the envelope number of the file.")
    om_fr_intrastat_declarant = fields.Selection(
        [('self', 'The company itself'), ('agent', 'An agent (third-party declarant)')],
        string='Declarant (EMEBI / VAT Summary)', default='self', required=True,
        help="Who files the declarations on DEBWEB2. An agent sends the file under its own VAT number and SIRET.")
    om_fr_intrastat_agent_id = fields.Many2one(
        'res.partner', string='Filing Agent',
        help="Third-party declarant filing for the company: its French VAT number and SIRET identify the sender "
             "of the file.")
    om_fr_eori = fields.Char(
        string='EORI Number',
        help="Economic operator number of the company at the customs (FR followed by the SIRET as a rule). It "
             "is not part of the DEBWEB2 file; it is kept with the customs data of the company.")
