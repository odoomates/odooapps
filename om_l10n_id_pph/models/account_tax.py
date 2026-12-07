from odoo import fields, models


class AccountTax(models.Model):
    _inherit = 'account.tax'

    om_id_kop_id = fields.Many2one(
        'om.l10n.id.kop', string='Tax Object Code (KOP)', index='btree_not_null',
        help="Indonesian tax object code (Kode Objek Pajak) of this withholding tax, printed on the bukti potong.")
    om_id_article = fields.Selection(related='om_id_kop_id.article', string='PPh Article')
