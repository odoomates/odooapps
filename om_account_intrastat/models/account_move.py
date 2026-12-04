from odoo import fields, models

from .res_company import TRANSPORT_MODES


class AccountMove(models.Model):
    _inherit = 'account.move'

    om_intrastat_transaction_id = fields.Many2one(
        'om.intrastat.transaction', string='Nature of Transaction',
        help="Intrastat nature of transaction of this invoice. Empty: the default of the company.")
    om_intrastat_transport_mode = fields.Selection(
        TRANSPORT_MODES, string='Mode of Transport',
        help="Intrastat mode of transport of this invoice. Empty: the default of the company.")
    om_intrastat_country_id = fields.Many2one(
        'res.country', string='Intrastat Country',
        help="Member state the goods were sent to (customer invoices) or came from (vendor bills). Empty: the "
             "country of the delivery address, else of the partner.")
    om_intrastat_exclude = fields.Boolean(
        string='Not in Intrastat', copy=False,
        help="Leave this invoice out of the Intrastat declarations, e.g. a credit note that only corrects a "
             "price.")


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    om_intrastat_code_id = fields.Many2one(
        'om.intrastat.code', string='Commodity Code',
        help="Intrastat commodity code of this line. Empty: the code of the product (or of its category).")
    om_intrastat_origin_country_id = fields.Many2one(
        'res.country', string='Country of Origin',
        help="Intrastat country of origin of this line. Empty: the country of origin of the product.")
    om_intrastat_transaction_id = fields.Many2one(
        'om.intrastat.transaction', string='Nature of Transaction',
        help="Intrastat nature of transaction of this line. Empty: the one of the invoice.")
