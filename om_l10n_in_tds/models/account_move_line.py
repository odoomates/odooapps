from odoo import api, fields, models

REASONS = [
    ('A', 'A - Lower or no deduction: certificate (s.197 / s.395)'),
    ('B', 'B - No deduction: declaration (s.197A / s.393(6))'),
    ('C', 'C - Higher rate: PAN missing or inoperative'),
    ('T', 'T - No deduction: transporter'),
    ('Y', 'Y - No deduction: below the threshold'),
    ('S', 'S - No deduction: software / tax under another provision'),
    ('Z', 'Z - Lower or no deduction: notification'),
]


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    # Set on vendor bill lines by the TDS rules; read by the tax computation (account.tax).
    om_tds_applied = fields.Boolean(string='TDS Rules Applied', copy=False)
    om_tds_tax_id = fields.Many2one('account.tax', string='TDS Tax', copy=False)
    om_tds_section_id = fields.Many2one(related='om_tds_tax_id.om_tds_section_id', string='TDS Section')
    om_tds_source_subtotal = fields.Monetary(
        currency_field='currency_id', copy=False,
        help="Line amount the rules were applied on; a changed amount makes the rules apply again.")
    om_tds_base_currency = fields.Monetary(string='TDS Base (Currency)', currency_field='currency_id', copy=False)
    om_tds_amount_currency = fields.Monetary(string='TDS (Currency)', currency_field='currency_id', copy=False)
    om_tds_base = fields.Monetary(string='TDS Base', currency_field='company_currency_id', copy=False)
    om_tds_amount = fields.Monetary(string='TDS Amount', currency_field='company_currency_id', copy=False)
    om_tds_extra_base = fields.Monetary(
        string='Earlier Amounts', currency_field='company_currency_id', copy=False,
        help="Amounts of earlier bills of the year added to this line's base when the aggregate limit was crossed "
             "(negative for the part below the limit of a purchase of goods).")
    om_tds_rate = fields.Float(string='TDS Rate', digits=(16, 4), copy=False)
    om_tds_reason = fields.Selection(REASONS, string='Lower / No Deduction Reason', copy=False)
    om_tds_certificate_id = fields.Many2one(
        'om.l10n.in.tds.certificate', string='Lower Deduction Certificate', copy=False, index='btree_not_null')
    om_tds_certificate_base = fields.Monetary(
        string='Certificate Amount Used', currency_field='company_currency_id', copy=False)
    om_tds_note = fields.Char(string='TDS Note', copy=False)
    om_tds_challan_id = fields.Many2one(
        'om.l10n.in.tds.challan', string='Challan', copy=False, index='btree_not_null',
        help="Challan (ITNS 281) the tax of this journal item was deposited with.")

    def _om_tds_manual_tax_amounts(self, base_line):
        """ Withholding amounts of a line set by the TDS rules, in the format of 'manual_tax_amounts'. """
        self.ensure_one()
        if not self.om_tds_applied or self.display_type != 'product' or not self.om_tds_tax_id:
            return None
        tax = self.om_tds_tax_id
        if tax not in base_line['tax_ids'] or not tax.is_withholding_tax:
            return None
        currency = self.currency_id or self.company_currency_id
        if currency.compare_amounts(self.om_tds_source_subtotal, self.price_subtotal):
            return None  # the line changed since the rules were applied: the tax rate applies
        sign = base_line.get('sign') or 1
        rate = base_line.get('rate') or 1.0
        company_currency = self.company_currency_id
        base_currency = sign * self.om_tds_base_currency
        tax_currency = -sign * self.om_tds_amount_currency
        return {str(tax.id): {
            'base_amount_currency': base_currency,
            'base_amount': company_currency.round(base_currency / rate),
            'tax_amount_currency': tax_currency,
            'tax_amount': company_currency.round(tax_currency / rate),
        }}

    def _om_tds_reset(self):
        self.write({
            'om_tds_applied': False, 'om_tds_tax_id': False, 'om_tds_source_subtotal': 0.0,
            'om_tds_base_currency': 0.0, 'om_tds_amount_currency': 0.0, 'om_tds_base': 0.0, 'om_tds_amount': 0.0,
            'om_tds_extra_base': 0.0, 'om_tds_rate': 0.0, 'om_tds_reason': False, 'om_tds_certificate_id': False,
            'om_tds_certificate_base': 0.0, 'om_tds_note': False,
        })

    @api.model
    def _om_tds_deduction_domain(self, company, kind='tds'):
        """ Journal items carrying a deducted (TDS) or collected (TCS) tax of a section, for the company's TAN. """
        type_tax_use = 'purchase' if kind == 'tds' else 'sale'
        return [
            ('company_id', 'child_of', company.root_id.id),
            ('parent_state', '=', 'posted'),
            ('tax_line_id.om_tds_section_id.kind', '=', kind),
            ('tax_line_id.type_tax_use', '=', type_tax_use),
        ]
