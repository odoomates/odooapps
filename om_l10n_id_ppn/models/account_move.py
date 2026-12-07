import re

from odoo import api, fields, models
from odoo.exceptions import ValidationError

TRANSACTION_CODES = {'%02d' % code for code in range(1, 11)}
SEPARATORS = re.compile(r'[\s.\-/]')


def clean_faktur_number(value):
    """The e-Faktur number without the separators people type (spaces, dots, dashes, slashes)."""
    return SEPARATORS.sub('', value or '')


def faktur_problem(value):
    """None when the number looks like a Coretax e-Faktur number, else the reason: 'missing', 'length' or 'code'.

    A Coretax e-Faktur number has 17 digits, the first two the transaction code (01 to 10). The split of the other
    15 digits is not checked."""
    number = clean_faktur_number(value)
    if not number:
        return 'missing'
    if not number.isdigit() or len(number) != 17:
        return 'length'
    if number[:2] not in TRANSACTION_CODES:
        return 'code'
    return None


class AccountMove(models.Model):
    _inherit = 'account.move'

    om_id_ppn_show = fields.Boolean(compute='_compute_om_id_ppn_show')
    om_id_faktur_number = fields.Char(
        string='Supplier e-Faktur Number', copy=False, tracking=True,
        help="Number of the e-Faktur of the supplier (17 digits, the first two are the transaction code). On a vendor "
             "refund: the number of the e-Faktur that is returned.")
    om_id_faktur_date = fields.Date(string='Supplier e-Faktur Date', copy=False,
                                    help="Date of the e-Faktur of the supplier.")
    om_id_ppn_creditable = fields.Boolean(
        string='Input VAT Credited (Indonesia)', default=True, copy=False,
        help="Clear it when the input VAT of this bill is not credited in the VAT return (it then goes to the input "
             "VAT not credited).")
    om_id_import_doc_number = fields.Char(
        string='Import Document (PIB)', copy=False,
        help="Number of the import declaration (PIB) or other document treated as a tax invoice, for the input VAT "
             "on imports.")
    om_id_import_doc_date = fields.Date(string='Import Document Date', copy=False)

    @api.depends('move_type', 'country_code')
    def _compute_om_id_ppn_show(self):
        for move in self:
            move.om_id_ppn_show = move.country_code == 'ID' and move.move_type in ('in_invoice', 'in_refund')

    @api.model
    def _om_id_clean(self, vals):
        if vals.get('om_id_faktur_number'):
            vals['om_id_faktur_number'] = clean_faktur_number(vals['om_id_faktur_number'])
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([self._om_id_clean(dict(vals)) for vals in vals_list])

    def write(self, vals):
        return super().write(self._om_id_clean(dict(vals)))

    @api.constrains('om_id_faktur_number')
    def _check_om_id_faktur_number(self):
        for move in self.filtered('om_id_faktur_number'):
            problem = faktur_problem(move.om_id_faktur_number)
            if problem == 'length':
                raise ValidationError(self.env._(
                    "The e-Faktur number %(number)s of %(move)s must have 17 digits.",
                    number=move.om_id_faktur_number, move=move.display_name))
            if problem == 'code':
                raise ValidationError(self.env._(
                    "The e-Faktur number %(number)s of %(move)s must start with a transaction code from 01 to 10.",
                    number=move.om_id_faktur_number, move=move.display_name))

    def _reverse_moves(self, default_values_list=None, cancel=False):
        # a vendor refund returns the e-Faktur of the bill (Retur Faktur Masukan)
        if not default_values_list:
            default_values_list = [{} for _move in self]
        for move, defaults in zip(self, default_values_list):
            if move.move_type == 'in_invoice' and move.om_id_faktur_number:
                defaults.setdefault('om_id_faktur_number', move.om_id_faktur_number)
                defaults.setdefault('om_id_faktur_date', move.om_id_faktur_date)
        return super()._reverse_moves(default_values_list=default_values_list, cancel=cancel)
