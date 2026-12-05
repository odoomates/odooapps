from odoo import fields, models

class ResCompany(models.Model):
    _inherit = 'res.company'

    om_in_division = fields.Selection(
        [('div1', 'Division I (Accounting Standards)'), ('div2', 'Division II (Ind AS)')],
        string="Schedule III Division", default='div1',
        help="The layout of the financial statements: Division I for companies under the Accounting Standards, "
             "Division II for companies under Ind AS.")
    # the Indian units next to those of the dynamic reports, in their order
    om_amount_unit = fields.Selection(
        selection_add=[('lakhs', 'Lakhs'), ('millions',), ('crores', 'Crores')],
        ondelete={'lakhs': 'set default', 'crores': 'set default'})
