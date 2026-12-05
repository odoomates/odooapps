from odoo import fields, models

TRANSPORT_MODES = [
    ('1', '1 Sea transport'),
    ('2', '2 Rail transport'),
    ('3', '3 Road transport'),
    ('4', '4 Air transport'),
    ('5', '5 Postal consignment'),
    ('7', '7 Fixed transport installation'),
    ('8', '8 Inland waterway transport'),
    ('9', '9 Own propulsion'),
]

CREDIT_NOTE_MODES = [
    ('negative', 'Deduct in the same flow'),
    ('return', 'Declare as a return'),
    ('exclude', 'Do not declare'),
]


class ResCompany(models.Model):
    _inherit = 'res.company'

    om_intrastat_transaction_id = fields.Many2one(
        'om.intrastat.transaction', string='Default Nature of Transaction',
        help="Used when neither the invoice nor its line sets one. Empty: 11 (outright purchase or sale).")
    om_intrastat_transport_mode = fields.Selection(
        TRANSPORT_MODES, string='Default Mode of Transport',
        help="Used when the invoice does not set one.")
    om_intrastat_region = fields.Char(
        string='Intrastat Region',
        help="Region of origin or destination of the goods, when your member state asks for it (in France the "
             "department, e.g. 69).")
    om_intrastat_credit_note_mode = fields.Selection(
        CREDIT_NOTE_MODES, string='Credit Notes in Intrastat', default='negative', required=True,
        help="Deduct in the same flow: a credit note lowers the value, mass and quantities of the flow of its "
             "invoice in the month of the credit note.\n"
             "Declare as a return: a customer credit note is an arrival and a vendor credit note a dispatch, "
             "with the nature of transaction 21 (return of goods).\n"
             "Do not declare: credit notes are left out, as when they only correct a price.")
