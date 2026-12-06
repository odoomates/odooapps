from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from .wht_common import CATEGORIES, STANDARD_RATES, TAG_REGEX


class SaWhtTreatyRate(models.Model):
    _name = 'om.l10n.sa.wht.treaty.rate'
    _description = 'Saudi WHT Treaty Rate'
    _order = 'country_id, category'

    _country_category_uniq = models.Constraint(
        'UNIQUE(country_id, category)', "There is already a treaty rate for this country and category.")

    country_id = fields.Many2one('res.country', string='Treaty Country', required=True,
                                 help="Country of residence of the payee, party to the double taxation agreement.")
    category = fields.Selection(CATEGORIES, required=True)
    rate = fields.Float(string='Treaty Rate (%)', digits=(16, 2), required=True,
                        help="Maximum rate of the agreement for this kind of payment.")
    standard_rate = fields.Float(string='Saudi Rate (%)', compute='_compute_standard_rate')
    note = fields.Char(help="Article of the agreement, conditions.")
    active = fields.Boolean(default=True)

    @api.depends('category')
    def _compute_standard_rate(self):
        for record in self:
            record.standard_rate = STANDARD_RATES.get(record.category, 0.0)

    @api.constrains('rate')
    def _check_rate(self):
        for record in self:
            if record.rate < 0 or record.rate > 100:
                raise ValidationError(_("The treaty rate is a percentage between 0 and 100."))


class ResPartner(models.Model):
    _inherit = 'res.partner'

    om_sa_wht_certificate_number = fields.Char(
        string='Tax Residency Certificate',
        help="Number of the tax residency certificate of the payee, needed for a reduced treaty rate.")
    om_sa_wht_certificate_date_from = fields.Date(string='Certificate Valid From')
    om_sa_wht_certificate_date_to = fields.Date(string='Certificate Valid To')
    om_sa_wht_treaty_country_id = fields.Many2one(
        'res.country', string='Treaty Country',
        help="Country of residence on the certificate; the country of the partner when left empty.")

    @api.constrains('om_sa_wht_certificate_date_from', 'om_sa_wht_certificate_date_to')
    def _check_om_sa_wht_certificate_dates(self):
        for partner in self:
            start, end = partner.om_sa_wht_certificate_date_from, partner.om_sa_wht_certificate_date_to
            if start and end and start > end:
                raise ValidationError(_("The certificate ends before it starts."))

    def _om_sa_wht_treaty(self, category, date):
        """The treaty rate record for a payment of this category on this date, when the payee has a tax
        residency certificate valid on that date."""
        self.ensure_one()
        partner = self.commercial_partner_id
        if not partner.om_sa_wht_certificate_number or not date:
            return self.env['om.l10n.sa.wht.treaty.rate']
        if (partner.om_sa_wht_certificate_date_from and date < partner.om_sa_wht_certificate_date_from) or \
                (partner.om_sa_wht_certificate_date_to and date > partner.om_sa_wht_certificate_date_to):
            return self.env['om.l10n.sa.wht.treaty.rate']
        country = partner.om_sa_wht_treaty_country_id or partner.country_id
        if not country or country.code == 'SA':
            return self.env['om.l10n.sa.wht.treaty.rate']
        # read by the tax computation of any user who enters a bill
        return self.env['om.l10n.sa.wht.treaty.rate'].sudo().search(
            [('country_id', '=', country.id), ('category', '=', category)], limit=1)


class AccountTax(models.Model):
    _inherit = 'account.tax'

    def _om_sa_wht_category(self):
        """(category, 'G' or 'D') of a withholding tax of l10n_sa, from its tax grids; None for other taxes."""
        self.ensure_one()
        if self.country_id.code != 'SA':
            return None
        for tag in self.invoice_repartition_line_ids.tag_ids.with_context(lang='en_US'):
            match = TAG_REGEX.match(tag.name or '')
            if match:
                return match.group(1), match.group(3)
        return None

    def _om_sa_wht_manual_amounts(self, base_line, record):
        """Withholding at the treaty rate, in the format of 'manual_tax_amounts', for a line of a vendor bill whose
        payee has a valid tax residency certificate of a treaty country with a lower rate."""
        move = record.move_id
        if not move.is_purchase_document(include_receipts=True) or record.display_type != 'product':
            return None
        partner = move.commercial_partner_id
        if not partner.om_sa_wht_certificate_number:
            return None
        date = move.invoice_date or move.date
        base = (base_line.get('price_unit') or 0.0) * (base_line.get('quantity') or 0.0) * \
            (1 - (base_line.get('discount') or 0.0) / 100.0)
        rate = base_line.get('rate') or 1.0
        company_currency = move.company_id.currency_id
        manual = {}
        for tax in base_line['tax_ids']:
            found = tax._om_sa_wht_category()
            if not found:
                continue
            category, mode = found
            treaty = partner._om_sa_wht_treaty(category, date)
            if not treaty or treaty.rate >= abs(tax.amount):
                continue
            if tax.amount_type == 'division':
                # grossed up: the payer bears the tax, computed on the amount paid grossed up at the treaty rate
                amount = base * treaty.rate / (100.0 - treaty.rate) if treaty.rate < 100 else 0.0
            else:
                amount = base * treaty.rate / 100.0 * (-1 if tax.amount < 0 else 1)
            currency = record.currency_id or company_currency
            amount = currency.round(amount)
            manual[str(tax.id)] = {
                'base_amount_currency': base,
                'base_amount': company_currency.round(base / rate),
                'tax_amount_currency': amount,
                'tax_amount': company_currency.round(amount / rate),
            }
        return manual or None

    def _prepare_base_line_for_taxes_computation(self, record, **kwargs):
        # EXTENDS 'account': a vendor bill line of a payee with a valid tax residency certificate withholds at the
        # treaty rate, on the bill and in the payment wizard; the tax itself is unchanged.
        base_line = super()._prepare_base_line_for_taxes_computation(record, **kwargs)
        manual = None
        if isinstance(record, models.BaseModel) and record._name == 'account.move.line' and base_line.get('tax_ids'):
            manual = self._om_sa_wht_manual_amounts(base_line, record)
        elif isinstance(record, dict):
            # a base line prepared again from a base line (the withholding lines of the payment wizard)
            manual = record.get('_om_sa_wht_manual')
        if manual:
            base_line['_om_sa_wht_manual'] = manual
            base_line['manual_tax_amounts'] = {**(base_line.get('manual_tax_amounts') or {}), **manual}
        return base_line
