from odoo import fields, models

from .regime import REGIMES


class AccountMove(models.Model):
    _inherit = 'account.move'

    om_fr_intrastat_regime = fields.Selection(
        REGIMES, string='Régime (EMEBI / VAT Summary)',
        help="French régime code of this invoice in the EMEBI and the VAT summary statement. Empty: from the "
             "flow, the nature of transaction, the credit notes and the VAT number of the customer (11/19 for "
             "arrivals, 21/29 for dispatches, 25 for credit notes deducted from dispatches, 31 for triangular "
             "operations). Set 26 on an invoice that only raises the value of earlier supplies.")
    om_fr_intrastat_triangular = fields.Boolean(
        string='Triangular Operation', copy=False,
        help="The goods were sent directly from another member state to the customer in a third member state: "
             "the invoice is declared with régime 31 in the VAT summary statement only.")
    om_fr_intrastat_department = fields.Char(
        string='EMEBI Department', size=3,
        help="French department the goods left (dispatches) or arrived at (arrivals), e.g. 69. Empty: the "
             "department of the warehouse, else the Intrastat region of the company, else the postal code of "
             "the company.")
