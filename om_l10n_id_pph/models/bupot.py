import re

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_round

from .countries import ALPHA3
from .kop import DOCUMENTS, FACILITIES, FACILITY_EFFECT, PP23_KOP


def rupiah(amount):
    """ Whole rupiah, half up (Coretax amounts have no decimals). """
    return int(float_round(amount or 0.0, precision_digits=0, rounding_method='HALF-UP'))


class OmL10nIdBupot(models.Model):
    _name = 'om.l10n.id.bupot'
    _description = 'Indonesian Withholding Slip (Bukti Potong)'
    _inherit = ['mail.thread']
    _order = 'withholding_date desc, id desc'
    _check_company_auto = True

    name = fields.Char(string='Number', required=True, copy=False, default='/', tracking=True)
    kind = fields.Selection(
        [('bppu', 'BPPU (resident)'), ('bpnr', 'BPNR (non-resident)')], string='Slip Type', required=True,
        compute='_compute_kind', store=True, readonly=False, precompute=True)
    state = fields.Selection(
        [('draft', 'Draft'), ('reported', 'Reported'), ('cancel', 'Cancelled')],
        default='draft', required=True, copy=False, tracking=True)
    source = fields.Selection(
        [('payment', 'Payment'), ('manual', 'Manual')],
        default='manual', required=True, readonly=True)
    company_id = fields.Many2one(
        'res.company', required=True, index=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    partner_id = fields.Many2one('res.partner', string='Income Recipient', required=True, index=True,
                                 tracking=True)
    payment_id = fields.Many2one('account.payment', string='Payment', index='btree_not_null', readonly=True,
                                 check_company=True)
    withholding_line_id = fields.Many2one(
        'account.payment.withholding.line', string='Withholding Line', index='btree_not_null', readonly=True,
        ondelete='restrict')
    move_id = fields.Many2one('account.move', string='Bill', index='btree_not_null', check_company=True)
    tax_id = fields.Many2one('account.tax', string='Withholding Tax', check_company=True)
    kop_id = fields.Many2one('om.l10n.id.kop', string='Tax Object Code', required=True, tracking=True)
    article = fields.Selection(related='kop_id.article', store=True, string='Article')
    facility = fields.Selection(FACILITIES, required=True, default='N/A', tracking=True)
    facility_number = fields.Char(string='Facility Number')
    tax_base = fields.Monetary(string='Tax Base (DPP)', currency_field='currency_id', tracking=True)
    deemed = fields.Float(string='Deemed %', digits=(16, 4), default=100.0)
    rate = fields.Float(digits=(16, 4), tracking=True)
    tax_amount = fields.Monetary(
        string='Income Tax', currency_field='currency_id', compute='_compute_tax_amount', store=True,
        help="Tax base x deemed % x rate, in whole rupiah (0 under an exemption or a government-borne facility).")
    withheld_amount = fields.Monetary(
        string='Withheld', currency_field='currency_id', readonly=True,
        help="Amount withheld on the payment, in company currency.")
    document_type = fields.Selection(DOCUMENTS, string='Reference Document', required=True,
                                     default='CommercialInvoice')
    document_number = fields.Char(string='Document Number')
    document_date = fields.Date(string='Document Date')
    withholding_date = fields.Date(string='Withholding Date', required=True, default=fields.Date.context_today,
                                   tracking=True)
    period_month = fields.Integer(string='Tax Month', compute='_compute_period', store=True)
    period_year = fields.Integer(string='Tax Year', compute='_compute_period', store=True)
    return_id = fields.Many2one('om.l10n.id.pph.return', string='SPT Masa', index='btree_not_null', readonly=True,
                                ondelete='set null')
    counterpart_tin = fields.Char(string='Recipient NPWP / NIK / TIN', compute='_compute_counterpart',
                                  store=True, readonly=False)
    counterpart_tku = fields.Char(string='Recipient ID TKU', compute='_compute_counterpart', store=True,
                                  readonly=False)
    counterpart_name = fields.Char(string='Recipient Name', compute='_compute_counterpart', store=True,
                                   readonly=False)
    counterpart_country = fields.Char(string='Country Code (ISO 3)', size=3, compute='_compute_counterpart',
                                      store=True, readonly=False)
    counterpart_address = fields.Char(string='Recipient Address', compute='_compute_counterpart', store=True,
                                      readonly=False)
    counterpart_birth_date = fields.Date(string='Date of Birth')
    counterpart_birth_city = fields.Char(string='Place of Birth')
    counterpart_passport = fields.Char(string='Passport Number')
    counterpart_kitas = fields.Char(string='KITAS Number')
    note = fields.Char()

    _withholding_line_unique = models.Constraint(
        'unique(withholding_line_id)', 'A payment withholding line has one bukti potong only.')

    @api.depends('partner_id')
    def _compute_kind(self):
        for slip in self:
            slip.kind = 'bppu' if not slip.partner_id or slip.partner_id._om_id_is_resident() else 'bpnr'

    @api.depends('withholding_date')
    def _compute_period(self):
        for slip in self:
            slip.period_month = slip.withholding_date.month if slip.withholding_date else 0
            slip.period_year = slip.withholding_date.year if slip.withholding_date else 0

    @api.depends('tax_base', 'deemed', 'rate', 'facility')
    def _compute_tax_amount(self):
        for slip in self:
            if FACILITY_EFFECT.get(slip.facility) == 'zero':
                slip.tax_amount = 0.0
            else:
                slip.tax_amount = rupiah(slip.tax_base * slip.deemed / 100.0 * slip.rate / 100.0)

    @api.depends('partner_id')
    def _compute_counterpart(self):
        for slip in self:
            partner = slip.partner_id
            if not partner:
                continue
            commercial = partner.commercial_partner_id
            slip.counterpart_tin = partner._om_id_tin()
            slip.counterpart_tku = partner._om_id_tku()
            slip.counterpart_name = commercial.name
            slip.counterpart_country = ALPHA3.get(commercial.country_id.code or '', '')
            slip.counterpart_address = ', '.join(filter(None, [
                commercial.street, commercial.street2, commercial.city, commercial.country_id.name]))

    @api.onchange('kop_id')
    def _onchange_kop_id(self):
        if self.kop_id and self.facility not in ('PP23', 'COD', 'ETC'):
            self.rate = self.kop_id.rate
            self.deemed = self.kop_id.deemed or 100.0

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', '/') == '/':
                company = self.env['res.company'].browse(vals.get('company_id')) or self.env.company
                vals['name'] = self.env['ir.sequence'].with_company(company).next_by_code('om.l10n.id.bupot') or '/'
        return super().create(vals_list)

    def write(self, vals):
        locked = set(vals) - {'state', 'return_id', 'note', 'message_main_attachment_id'}
        if locked and self.filtered(lambda s: s.state == 'reported'):
            raise UserError(self.env._("A bukti potong of a filed SPT Masa cannot be changed: reset the SPT "
                                       "to draft first."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_reported(self):
        if self.filtered(lambda s: s.state == 'reported'):
            raise UserError(self.env._("A bukti potong of a filed SPT Masa cannot be deleted."))

    def action_cancel(self):
        self.filtered(lambda s: s.state == 'draft').write({'state': 'cancel', 'return_id': False})

    def action_draft(self):
        self.filtered(lambda s: s.state == 'cancel').write({'state': 'draft'})

    # ------------------------------------------------------------------------------------------------------------
    # Building the slips from the books
    # ------------------------------------------------------------------------------------------------------------

    @api.model
    def _om_kop_and_facility(self, partner, company, kop, date):
        """ (tax object code, facility record) of a slip: a PP 23 / PP 55 recipient gets the final-rate code. """
        facility = self.env['om.l10n.id.pph.facility'].sudo()._om_find(partner, company, kop, date)
        if facility.facility == 'PP23':
            kop = self.env['om.l10n.id.kop']._om_find(PP23_KOP) or kop
        return kop, facility

    @api.model
    def _om_rate_values(self, kop, facility, tax):
        if facility and FACILITY_EFFECT.get(facility.facility) == 'rate':
            rate = facility.rate
        elif tax and abs(tax.amount) and (not kop or tax.om_id_kop_id == kop):
            rate = abs(tax.amount)
        else:
            rate = kop.rate
        return {
            'facility': facility.facility if facility else 'N/A',
            'facility_number': facility.number if facility else False,
            'rate': rate,
            'deemed': kop.deemed or 100.0,
        }

    @api.model
    def _om_document_values(self, bills):
        bill = bills[:1]
        if not bill:
            return {}
        return {
            'move_id': bill.id,
            'document_type': 'CommercialInvoice',
            'document_number': bill.ref or bill.name,
            'document_date': bill.invoice_date or bill.date,
        }

    @api.model
    def _om_generate_from_payments(self, company, date_from, date_to):
        """One slip per withholding line of the posted vendor payments of the period (PPh taxes with a tax object
        code), with the facility of the recipient on the payment date. A slip under an exemption or a government
        borne facility withholds nothing but is reported too."""
        lines = self.env['account.payment.withholding.line'].search([
            ('company_id', 'child_of', company.id),
            ('payment_id.state', 'in', ('paid', 'reconciled')),
            ('payment_id.date', '>=', date_from),
            ('payment_id.date', '<=', date_to),
            ('tax_id.type_tax_use', '=', 'purchase'),
            ('tax_id.om_id_kop_id', '!=', False),
            ('om_id_bupot_ids', '=', False),
        ])
        vals_list = []
        for line in lines:
            payment = line.payment_id
            tax = line.tax_id
            bills = (payment.invoice_ids | payment.reconciled_bill_ids).filtered(
                lambda move: move.move_type in ('in_invoice', 'in_refund'))
            kop, facility = self._om_kop_and_facility(payment.partner_id, payment.company_id, tax.om_id_kop_id,
                                                      payment.date)
            company_currency = payment.company_id.currency_id
            base = line.base_amount
            withheld = line.amount
            if payment.currency_id != company_currency:
                base = payment.currency_id._convert(base, company_currency, payment.company_id, payment.date)
                withheld = payment.currency_id._convert(withheld, company_currency, payment.company_id, payment.date)
            vals_list.append({
                'name': line.name or '/',
                'source': 'payment',
                'company_id': payment.company_id.id,
                'partner_id': payment.partner_id.id,
                'payment_id': payment.id,
                'withholding_line_id': line.id,
                'tax_id': tax.id,
                'kop_id': kop.id,
                'tax_base': rupiah(abs(base)),
                'withheld_amount': abs(withheld),
                'withholding_date': payment.date,
                'document_type': 'CommercialInvoice',
                'document_number': payment.memo or payment.name,
                'document_date': payment.date,
                **self._om_rate_values(kop, facility, tax),
                **self._om_document_values(bills),
            })
        return self.create(vals_list)

    # ------------------------------------------------------------------------------------------------------------
    # Checks and Coretax values
    # ------------------------------------------------------------------------------------------------------------

    def _om_issues(self):
        """ Problems that Coretax would refuse, as a list of texts. """
        self.ensure_one()
        issues = []
        label = f"{self.name} ({self.partner_id.display_name})"
        if self.kind == 'bppu':
            if not re.fullmatch(r'\d{16}', self.counterpart_tin or ''):
                issues.append(self.env._("%s: the recipient's NPWP / NIK must have 16 digits.", label))
            if not re.fullmatch(r'\d{22}', self.counterpart_tku or ''):
                issues.append(self.env._("%s: the recipient's ID TKU must have 22 digits.", label))
            if not self.kop_id.for_bppu:
                issues.append(self.env._("%(slip)s: code %(code)s is not a resident (BPPU) code.", slip=label, code=self.kop_id.code))
        else:
            if not self.counterpart_tin:
                issues.append(self.env._("%s: the recipient's foreign TIN is missing.", label))
            if not re.fullmatch(r'[A-Z]{3}', self.counterpart_country or ''):
                issues.append(self.env._("%s: the recipient's country code (ISO 3) is missing.", label))
            if not self.counterpart_address:
                issues.append(self.env._("%s: the recipient's address is missing.", label))
            if not self.kop_id.for_bpnr:
                issues.append(self.env._("%(slip)s: code %(code)s is not a non-resident (BPNR) code.", slip=label, code=self.kop_id.code))
            if self.facility == 'COD' and not self.facility_number:
                issues.append(self.env._("%s: the SKD number is missing.", label))
        if not self.document_number or not self.document_date:
            issues.append(self.env._("%s: the reference document number and date are needed.", label))
        if self.tax_base <= 0:
            issues.append(self.env._("%s: the tax base must be above zero.", label))
        return issues

    def _om_coretax_values(self, company_tku):
        """ Ordered (tag, value) pairs of one Bpu / BPNR element of the Coretax XML. None = xsi:nil. """
        self.ensure_one()
        common_tail = [
            ('Document', self.document_type),
            ('DocumentNumber', self.document_number),
            ('DocumentDate', self.document_date.isoformat() if self.document_date else None),
        ]
        rate = '%g' % self.rate
        if self.kind == 'bppu':
            return [
                ('TaxPeriodMonth', str(self.period_month)),
                ('TaxPeriodYear', str(self.period_year)),
                ('CounterpartTin', self.counterpart_tin),
                ('IDPlaceOfBusinessActivityOfIncomeRecipient', self.counterpart_tku),
                ('TaxCertificate', self.facility),
                ('TaxObjectCode', self.kop_id.code),
                ('TaxBase', str(rupiah(self.tax_base))),
                ('Rate', rate),
                *common_tail,
                ('IDPlaceOfBusinessActivity', company_tku),
                ('GovTreasurerOpt', 'N/A'),
                ('SP2DNumber', None),
                ('WithholdingDate', self.withholding_date.isoformat()),
            ]
        return [
            ('TaxPeriodMonth', str(self.period_month)),
            ('TaxPeriodYear', str(self.period_year)),
            ('CounterpartTin', self.counterpart_tin),
            ('CounterpartReceiptNumber', self.facility_number if self.facility == 'COD' else None),
            ('CounterpartName', self.counterpart_name),
            ('CounterpartCountry', self.counterpart_country),
            ('CounterpartAddress', self.counterpart_address),
            ('CounterpartDob', self.counterpart_birth_date.isoformat() if self.counterpart_birth_date else None),
            ('CounterpartBirthCity', self.counterpart_birth_city or None),
            ('CounterpartPassport', self.counterpart_passport or None),
            ('CounterpartKitas', self.counterpart_kitas or None),
            ('TaxCertificate', self.facility),
            ('TaxObjectCode', self.kop_id.code),
            ('GrossIncome', str(rupiah(self.tax_base))),
            ('Deemed', '%g' % self.deemed),
            ('Rate', rate),
            *common_tail,
            ('GovTreasurerOpt', 'N/A'),
            ('SP2DNumber', None),
            ('WithholdingDate', self.withholding_date.isoformat()),
            ('IDPlaceOfBusinessActivity', company_tku),
        ]
