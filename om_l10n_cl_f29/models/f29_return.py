"""The monthly F29 of Chile (declaración mensual y pago simultáneo de impuestos) on the tax return frame of
om_account_tax_return.

The boxes of the frame are the lines of the Chilean tax report of Odoo Community (``l10n_cl.tax_report``); the F29
codes are built from the posted documents of the month and their document types (l10n_latam), with the VAT of each
document placed by the tax grids of the Chilean taxes. The codes, the lines of the form and their meaning follow the
SII instructions of the F29 (instrucciones F29, version of 12 November 2024):

* debits: exports 585/20, exempt sales 586/142, invoices 503/502, boletas 110/111, debit notes 512/513, credit notes
  509/510 (subtracted), total debits 538;
* credits: purchases without credit 564/521 (taxed) and 584/562 (exempt), invoices 519/520, supermarkets 761/762,
  fixed assets 524/525, credit notes received 527/528 (subtracted), debit notes received 531/532, imports (DIN)
  534/535 and fixed assets imports 536/553, credit carried forward from the month before 504 (updated by the UTM,
  article 27 of D.L. 825), total credits 537;
* result: credit for next month 77 or VAT to pay 89;
* withholding on fees 151, PPM: gross income 563 x rate 115 = 62; total to pay 91.

The common-use VAT is credited in the proportion of the taxed sales (exports included) in the total sales from January
to the end of the month (article 23 N° 3 of D.L. 825 and article 43 of its regulation; exports counted as taxed is our
reading); the rest is non-recoverable. Other lines of the form (single tax of workers, specific taxes, additional
taxes, refunds...) are not computed: enter them on the SII site.
"""
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)

FILING_DAY = 20
SALE_TYPES = ('out_invoice', 'out_refund', 'out_receipt')
PURCHASE_TYPES = ('in_invoice', 'in_refund', 'in_receipt')
EXPORTS = {'110', '111', '112'}
EXEMPT_DOCUMENTS = {'32', '34', '38', '41'}
BOLETAS = {'35', '39'}
DEBIT_NOTES = {'55', '56', '111'}
CREDIT_NOTES = {'60', '61', '112'}
IMPORTS = {'914'}
FEES = {'70', '71'}
# the VAT tax grids of the Chilean tax report (report line xml id of l10n_cl) -> category of the VAT
CATEGORY_LINES = {
    'tax_report_iva_debito_fiscal': 'debit',
    'tax_report_compras_iva_recup': 'business',
    'tax_report_compras_iva_supermercado': 'supermarket',
    'tax_report_compras_iva_uso_comun': 'common_use',
    'tax_report_compras_iva_no_recup': 'not_recoverable',
    'tax_report_compras_iva_activo_fijo': 'fixed_asset',
    'tax_report_compras_iva_activo_fijo_uso_comun': 'fixed_asset_common',
    'tax_report_compras_iva_activo_fijo_no_recup': 'fixed_asset_not_recoverable',
}
# the purchase types of the RCV -> category of the VAT of the document
RCV_CATEGORIES = {'business': 'business', 'fixed_asset': 'fixed_asset', 'common_use': 'common_use',
                  'not_recoverable': 'not_recoverable', 'supermarket': 'supermarket'}
WITHHOLDING_LINE = 'tax_report_retencion_segunda_categ'
SECTIONS = [('debits', 'Debits and Sales'), ('credits', 'Credits and Purchases'), ('result', 'VAT Result'),
            ('income', 'Withholding and PPM'), ('total', 'Total to Pay'), ('info', 'Information')]
# (key, section, form line, count code, code, name, total formula)
ROWS = [
    ('20', 'debits', '1', '585', '20', _lt('Exports'), None),
    ('142', 'debits', '2', '586', '142', _lt('Exempt or non-taxed sales and services'), None),
    ('502', 'debits', '7', '503', '502', _lt('Invoices issued'), None),
    ('111', 'debits', '10', '110', '111', _lt('Boletas'), None),
    ('513', 'debits', '12', '512', '513', _lt('Debit notes issued'), None),
    ('510', 'debits', '13', '509', '510', _lt('Credit notes issued (subtracted)'), None),
    ('538', 'debits', '23', '', '538', _lt('Total debits'), (('502', 1), ('111', 1), ('513', 1), ('510', -1))),
    ('521', 'credits', '25', '564', '521', _lt('Taxed domestic purchases without credit (net)'), None),
    ('562', 'credits', '27', '584', '562', _lt('Exempt or non-taxed domestic purchases (net)'), None),
    ('520', 'credits', '28', '519', '520', _lt('Invoices received with credit'), None),
    ('762', 'credits', '29', '761', '762', _lt('Invoices received from supermarkets'), None),
    ('525', 'credits', '31', '524', '525', _lt('Fixed asset invoices'), None),
    ('528', 'credits', '32', '527', '528', _lt('Credit notes received (subtracted)'), None),
    ('532', 'credits', '33', '531', '532', _lt('Debit notes received'), None),
    ('535', 'credits', '34', '534', '535', _lt('Imports (DIN) of the business'), None),
    ('553', 'credits', '35', '536', '553', _lt('Imports (DIN) of fixed assets'), None),
    ('504', 'credits', '36', '', '504', _lt('Credit carried forward from the previous month (updated)'), None),
    ('537', 'credits', '49', '', '537', _lt('Total credits'),
     (('520', 1), ('762', 1), ('525', 1), ('528', -1), ('532', 1), ('535', 1), ('553', 1), ('504', 1))),
    ('77', 'result', '50', '', '77', _lt('Credit carried forward to the next month'), 'credit'),
    ('89', 'result', '50', '', '89', _lt('VAT to pay'), 'payable'),
    ('151', 'income', '61', '', '151', _lt('Withholding on fees (article 42 N° 2)'), None),
    ('62', 'income', '69', '', '62', _lt('PPM (gross income 563 x rate 115)'), None),
    ('91', 'total', '', '', '91', _lt('Total to pay'), (('89', 1), ('151', 1), ('62', 1))),
    ('common_use', 'info', '', '', '', _lt('Common-use VAT of the month'), None),
    ('common_credited', 'info', '', '', '', _lt('Common-use VAT credited (in 520 and 525)'), None),
    ('common_lost', 'info', '', '', '', _lt('Common-use VAT not credited (exempt share)'), None),
    ('not_recoverable', 'info', '', '', '', _lt('Non-recoverable VAT'), None),
    ('earlier_notes', 'info', '', '', '',
     _lt('Credit and debit notes correcting an earlier period (in the codes above)'), None),
]
ROW_INDEX = {row[0]: row for row in ROWS}


class OmL10nClF29(models.Model):
    """The F29 of a company and a month, on the tax return frame."""
    _name = 'om.l10n.cl.f29'
    _inherit = ['om.tax.return.mixin']
    _description = 'Chile F29'

    _om_line_model = 'om.l10n.cl.f29.box'
    _om_adjustment_model = 'om.l10n.cl.f29.adjustment'
    _om_check_model = 'om.l10n.cl.f29.check'

    vat = fields.Char(string='RUT')
    period_type = fields.Selection(default='monthly')
    date_due = fields.Date(help="The F29 is filed and paid by the 20th of the next month by the companies that file "
                                "it online and issue electronic invoices (the 12th otherwise).")
    reference = fields.Char(string='Folio', help="The folio the SII gives to the F29 filed.")
    line_ids = fields.One2many('om.l10n.cl.f29.box', 'return_id', string='Tax Report')
    adjustment_ids = fields.One2many('om.l10n.cl.f29.adjustment', 'return_id', string='Adjustments')
    check_ids = fields.One2many('om.l10n.cl.f29.check', 'return_id', string='Checks')
    code_ids = fields.One2many('om.l10n.cl.f29.code', 'return_id', string='F29 Codes')
    error_count = fields.Integer(compute='_compute_check_counts')
    warning_count = fields.Integer(compute='_compute_check_counts')
    common_use_ratio = fields.Float(
        string='Proportion of Taxed Sales (%)', digits=(16, 2), copy=False,
        help="Taxed sales (exports included) in the total sales from January to the end of the month: the share of "
             "the common-use VAT credited.")
    common_use_ratio_manual = fields.Boolean(
        string='Proportion Entered by Hand', copy=False,
        help="Keep the proportion entered instead of computing it from the sales of the year.")
    ppm_rate = fields.Float(string='PPM Rate (%)', digits=(16, 3), copy=False,
                            help="Code 115: taken from the company when the F29 is computed.")
    utm_value = fields.Float(string='UTM of the Month', digits=(16, 2), copy=False)
    utm_previous = fields.Float(string='UTM of the Previous Month', digits=(16, 2), copy=False)
    vat_payable = fields.Monetary(string='VAT to Pay (89)', compute='_compute_figures', store=True)
    credit_forward = fields.Monetary(string='Credit for Next Month (77)', compute='_compute_figures', store=True)
    total_due = fields.Monetary(string='Total to Pay (91)', compute='_compute_figures', store=True)

    @api.depends('check_ids.severity', 'check_ids.reviewed')
    def _compute_check_counts(self):
        self._om_compute_check_counts()

    @api.constrains('date_from', 'period_type', 'company_id')
    def _check_period(self):
        for record in self:
            if record.period_type != 'monthly':
                raise ValidationError(self.env._("The F29 is monthly."))
        return super()._check_period()

    @api.depends('code_ids.amount', 'code_ids.key')
    def _compute_figures(self):
        for record in self:
            amounts = record._om_cl_amounts()
            record.vat_payable = amounts.get('89', 0.0)
            record.credit_forward = amounts.get('77', 0.0)
            record.total_due = amounts.get('91', 0.0)

    def _om_cl_amounts(self):
        self.ensure_one()
        return {line.key: line.amount for line in self.code_ids}

    # ------------------------------------------------------------------
    # The frame
    # ------------------------------------------------------------------

    @api.model
    def _om_return_label(self):
        return self.env._("F29")

    @api.model
    def _om_default_report(self, company):
        return self.env.ref('l10n_cl.tax_report', raise_if_not_found=False) or self.env['account.report']

    @api.model
    def _om_due_date(self, date_to):
        """The 20th of the month after the period."""
        return date_to + relativedelta(days=1) + relativedelta(day=FILING_DAY)

    def _om_previous(self):
        """The F29 of the month before, of the same company."""
        self.ensure_one()
        if not self.date_from:
            return self.browse()
        return self.search([('company_id', '=', self.company_id.id), ('id', '!=', self.id or 0),
                            ('date_from', '=', self.date_from - relativedelta(months=1))], limit=1)

    def _om_xlsx_filename(self):
        self.ensure_one()
        vat = ''.join(char for char in (self.company_id.vat or '') if char.isalnum()) or str(self.company_id.id)
        return 'F29_%s_%s.xlsx' % (vat, self.date_to.strftime('%Y%m'))

    @api.model
    def _om_free_fields(self):
        return super()._om_free_fields() | {'code_ids'}

    def action_compute(self):
        result = super().action_compute()
        self._om_cl_compute_codes()
        self._om_run_checks()
        return result

    def action_print_pdf(self):
        self.ensure_one()
        return self.env.ref('om_l10n_cl_f29.action_report_f29').report_action(self)

    # ------------------------------------------------------------------
    # The documents of the month
    # ------------------------------------------------------------------

    def _om_cl_tag_categories(self):
        """{tax grid id: category} of the VAT grids of the Chilean tax report."""
        Tag = self.env['account.account.tag']
        country = self.env.ref('base.cl')
        categories = {}
        for xml_id, category in CATEGORY_LINES.items():
            report_line = self.env.ref('l10n_cl.%s' % xml_id, raise_if_not_found=False)
            for expression in report_line.expression_ids.filtered(lambda e: e.engine == 'tax_tags') \
                    if report_line else []:
                for tag in Tag._get_tax_tags(expression.formula.lstrip('-'), country.id):
                    categories[tag.id] = category
        return categories

    @api.model
    def _om_cl_document_code(self, move):
        """The SII code of the document type of ``move``; a document without a type counts by its move type."""
        if move.l10n_latam_document_type_id.code:
            return move.l10n_latam_document_type_id.code
        return {'out_invoice': '33', 'out_refund': '61', 'out_receipt': '39', 'in_invoice': '33',
                'in_refund': '61', 'in_receipt': '33'}.get(move.move_type, '33')

    def _om_cl_figures(self, move, categories):
        """{'vat': {category: amount}, 'taxed': net, 'exempt': net} of a document, in company currency, a credit
        note negative. The VAT of a purchase goes by the purchase type of the RCV when it is known."""
        sale = move.move_type in SALE_TYPES
        sign = -1 if sale else 1
        figures = {'vat': {}, 'taxed': 0.0, 'exempt': 0.0}
        for line in move.line_ids:
            if line.tax_line_id and line.tax_line_id.l10n_cl_sii_code == 14:
                category = next((categories[tag.id] for tag in line.tax_tag_ids if tag.id in categories),
                                'debit' if sale else 'business')
                figures['vat'][category] = figures['vat'].get(category, 0.0) + sign * line.balance
            elif line.display_type == 'product':
                if line.tax_ids.filtered(lambda tax: tax.l10n_cl_sii_code == 14):
                    figures['taxed'] += sign * line.balance
                else:
                    figures['exempt'] += sign * line.balance
        if not sale and hasattr(move, '_om_cl_rcv_purchase_type'):
            category = RCV_CATEGORIES.get(move._om_cl_rcv_purchase_type())
            if category:
                figures['vat'] = {category: sum(figures['vat'].values())} if figures['vat'] else {}
        return figures

    def _om_cl_documents(self, date_from, date_to, move_types):
        self.ensure_one()
        return self.env['account.move'].search([
            ('company_id', 'child_of', self.company_id.id), ('state', '=', 'posted'),
            ('move_type', 'in', move_types), ('date', '>=', date_from), ('date', '<=', date_to),
        ], order='date, id')

    def _om_cl_ratio(self, categories):
        """The proportion (%) of taxed sales, exports included, in the sales from January to the end of the month;
        100 without sales."""
        self.ensure_one()
        taxed = total = 0.0
        for move in self._om_cl_documents(self.date_to.replace(month=1, day=1), self.date_to, SALE_TYPES):
            figures = self._om_cl_figures(move, categories)
            if self._om_cl_document_code(move) in EXPORTS:
                taxed += figures['taxed'] + figures['exempt']
            else:
                taxed += figures['taxed']
            total += figures['taxed'] + figures['exempt']
        if self.currency_id.is_zero(total):
            return 100.0
        return round(max(0.0, min(1.0, taxed / total)) * 100.0, 2)

    def _om_cl_withholding_on_fees(self):
        """Code 151: from the Honorarios module when installed, else from the second category withholding line of
        the tax report."""
        self.ensure_one()
        if 'om.l10n.cl.honorarios.report' in self.env:
            return self.env['om.l10n.cl.honorarios.report']._om_cl_total(self.company_id, self.date_from,
                                                                          self.date_to)
        report_line = self.env.ref('l10n_cl.%s' % WITHHOLDING_LINE, raise_if_not_found=False)
        if not report_line:
            return 0.0
        evaluator = self._om_evaluator()
        return -sum(evaluator.value(expression) or 0.0 for expression in report_line.expression_ids)

    def _om_cl_values(self):
        """{row key: {'count', 'amount', 'base', 'rate'}} of the codes computed from the documents of the month."""
        self.ensure_one()
        currency = self.currency_id
        categories = self._om_cl_tag_categories()
        values = {key: {'count': 0, 'amount': 0.0, 'base': 0.0, 'rate': 0.0} for key in ROW_INDEX}
        documents = {key: set() for key in ROW_INDEX}

        def add(key, amount, move=None):
            values[key]['amount'] += amount
            if move:
                documents[key].add(move.id)

        ratio = (self.common_use_ratio if self.common_use_ratio_manual else self._om_cl_ratio(categories)) / 100.0
        gross_income = self._om_cl_add_sales(categories, add)
        self._om_cl_add_purchases(categories, ratio, add)
        for key in values:
            values[key]['count'] = len(documents[key])
            values[key]['amount'] = currency.round(values[key]['amount'])
        # credit carried forward from the previous month, updated by the variation of the UTM
        previous = self._om_previous()
        carried = previous._om_cl_amounts().get('77', 0.0) if previous else 0.0
        if carried and self.utm_value and self.utm_previous:
            carried = carried * self.utm_value / self.utm_previous
        values['504']['amount'] = currency.round(carried)
        values['151']['amount'] = currency.round(self._om_cl_withholding_on_fees())
        values['62']['base'] = currency.round(gross_income)
        values['62']['rate'] = self.ppm_rate
        values['62']['amount'] = currency.round(gross_income * self.ppm_rate / 100.0)
        return values

    def _om_cl_add_sales(self, categories, add):
        """ Adds the codes of the sales documents of the month with `add`; :return: their net income """
        gross_income = 0.0
        for move in self._om_cl_documents(self.date_from, self.date_to, SALE_TYPES):
            code = self._om_cl_document_code(move)
            figures = self._om_cl_figures(move, categories)
            vat = sum(figures['vat'].values())
            net = figures['taxed'] + figures['exempt']
            gross_income += net
            if code in EXPORTS:
                add('20', net, move)
            elif code in EXEMPT_DOCUMENTS:
                add('142', net, move)
            elif code in BOLETAS:
                add('111', vat, move)
            elif code in DEBIT_NOTES:
                add('513', vat, move)
            elif code in CREDIT_NOTES or move.move_type == 'out_refund':
                add('510', -vat, move)
            else:
                add('502', vat, move)
                if figures['exempt']:
                    add('142', figures['exempt'])
            self._om_cl_add_earlier_note(move, code, vat, add)
        return gross_income

    def _om_cl_add_purchases(self, categories, ratio, add):
        """ Adds the codes of the purchase documents of the month with `add`, the VAT of common use credited at
        `ratio` """
        for move in self._om_cl_documents(self.date_from, self.date_to, PURCHASE_TYPES):
            code = self._om_cl_document_code(move)
            if code in FEES:
                continue
            figures = self._om_cl_figures(move, categories)
            vat = figures['vat']
            common = vat.get('common_use', 0.0) + vat.get('fixed_asset_common', 0.0)
            add('common_use', common)
            add('common_credited', common * ratio)
            add('common_lost', common * (1.0 - ratio))
            not_recoverable = vat.get('not_recoverable', 0.0) + vat.get('fixed_asset_not_recoverable', 0.0)
            add('not_recoverable', not_recoverable)
            business = vat.get('business', 0.0) + vat.get('common_use', 0.0) * ratio
            fixed = vat.get('fixed_asset', 0.0) + vat.get('fixed_asset_common', 0.0) * ratio
            supermarket = vat.get('supermarket', 0.0)
            recoverable = business + fixed + supermarket
            if code in IMPORTS:
                add('553' if abs(fixed) > abs(business + supermarket) else '535', recoverable, move)
            elif code in CREDIT_NOTES or move.move_type == 'in_refund':
                add('528', -recoverable, move)
            elif code in DEBIT_NOTES:
                add('532', recoverable, move)
            else:
                if business or vat.get('common_use'):
                    add('520', business, move)
                if supermarket:
                    add('762', supermarket, move)
                if fixed or vat.get('fixed_asset_common'):
                    add('525', fixed, move)
                if not vat:
                    add('562', figures['exempt'], move)
                elif not recoverable and not common:
                    add('521', figures['taxed'], move)
            self._om_cl_add_earlier_note(move, code, recoverable, add)

    def _om_cl_add_earlier_note(self, move, code, vat, add):
        """A credit or debit note correcting a document of an earlier period goes on its own information line."""
        is_note = code in CREDIT_NOTES or code in DEBIT_NOTES or move.move_type in ('out_refund', 'in_refund')
        origin = move.reversed_entry_id
        if not origin and 'debit_origin_id' in move._fields:
            origin = move.debit_origin_id
        if is_note and origin and origin.date and origin.date < self.date_from:
            add('earlier_notes', vat, move)

    def _om_cl_compute_codes(self):
        """Compute the F29 codes; a code changed by hand keeps its amount, the totals follow."""
        for record in self:
            record.with_context(**{record._om_compute_key: True}).write({
                'ppm_rate': record.company_id.om_cl_ppm_rate,
                'utm_value': self.env['om.l10n.cl.utm']._om_cl_value(record.date_from),
                'utm_previous': self.env['om.l10n.cl.utm']._om_cl_value(record.date_from - relativedelta(months=1)),
            })
            if not record.common_use_ratio_manual:
                record.with_context(**{record._om_compute_key: True}).common_use_ratio = record._om_cl_ratio(
                    record._om_cl_tag_categories())
            values = record._om_cl_values()
            existing = {line.key: line for line in record.code_ids}
            Code = self.env['om.l10n.cl.f29.code'].with_context(**{record._om_compute_key: True})
            vals_list = []
            for sequence, (key, section, form_line, count_code, code, name, formula) in enumerate(ROWS, start=1):
                computed = values[key]
                vals = {'sequence': sequence, 'section': section, 'form_line': form_line, 'count_code': count_code,
                        'code': code, 'name': str(name), 'is_total': bool(formula), 'count': computed['count'],
                        'base': computed['base'], 'rate': computed['rate'], 'computed_amount': computed['amount']}
                line = existing.pop(key, None)
                if line:
                    if not line.is_manual:
                        vals['amount'] = computed['amount']
                    line.with_context(**{record._om_compute_key: True}).write(vals)
                else:
                    vals_list.append({'return_id': record.id, 'key': key, 'amount': computed['amount'], **vals})
            Code.create(vals_list)
            record._om_cl_refresh_totals()

    def _om_cl_refresh_totals(self):
        """The totals of the codes (538, 537, 77, 89, 91) from the codes as they stand."""
        for record in self:
            currency = record.currency_id
            lines = {line.key: line for line in record.code_ids}
            amounts = {key: line.amount for key, line in lines.items()}

            def total(key):
                formula = ROW_INDEX[key][6]
                return currency.round(sum(amounts.get(part, 0.0) * sign for part, sign in formula))

            amounts['538'] = total('538')
            amounts['537'] = total('537')
            difference = amounts['538'] - amounts['537']
            amounts['89'] = max(difference, 0.0)
            amounts['77'] = max(-difference, 0.0)
            amounts['91'] = total('91')
            for key in ('538', '537', '89', '77', '91'):
                line = lines.get(key)
                if line and (line.amount != amounts[key] or line.computed_amount != amounts[key]):
                    line.with_context(**{record._om_compute_key: True}).write(
                        {'amount': amounts[key], 'computed_amount': amounts[key]})

    # ------------------------------------------------------------------
    # Checks before filing
    # ------------------------------------------------------------------

    def _om_cl_report_total(self, xml_ids):
        """The sum of the lines ``xml_ids`` of the Chilean tax report for the month (signs of the report)."""
        evaluator = self._om_evaluator()
        total = 0.0
        for xml_id in xml_ids:
            report_line = self.env.ref('l10n_cl.%s' % xml_id, raise_if_not_found=False)
            if report_line:
                total += sum(evaluator.value(expression) or 0.0 for expression in report_line.expression_ids)
        return self.currency_id.round(total)

    def _om_check_values(self):
        company = self.company_id
        checks = super()._om_check_values()

        def add(severity, code, message, move=None, partner=None):
            partner = partner or (move and move.commercial_partner_id) or self.env['res.partner']
            checks.append({'severity': severity, 'code': code, 'message': message,
                           'move_id': move.id if move else False, 'partner_id': partner.id})

        for check in checks:
            if check['code'] == 'company_vat':
                check['message'] = self.env._("The RUT of %(company)s is missing.", company=company.name)
        if not self.code_ids:
            return checks
        amounts = self._om_cl_amounts()
        currency = self.currency_id
        debits = amounts.get('502', 0.0) + amounts.get('111', 0.0) + amounts.get('513', 0.0) \
            - amounts.get('510', 0.0)
        report_debits = self._om_cl_report_total(['tax_report_iva_debito_fiscal'])
        if not currency.is_zero(debits - report_debits):
            add('warning', 'debits_report', self.env._(
                "The VAT of the sales documents (%(documents)s) differs from the VAT debit of the tax report "
                "(%(report)s): look for VAT booked outside invoices.", documents=debits, report=report_debits))
        previous = self._om_previous()
        if previous:
            carried = previous._om_cl_amounts().get('77', 0.0)
            if carried and (not self.utm_value or not self.utm_previous):
                add('warning', 'utm', self.env._(
                    "Enter the UTM values of this month and the month before: the credit carried forward (504) is "
                    "not updated without them."))
        elif self.search_count([('company_id', '=', company.id), ('date_from', '<', self.date_from)], limit=1):
            add('warning', 'previous_missing', self.env._(
                "There is no F29 for the month before: the credit carried forward (504) is not known."))
        if not self.ppm_rate and self.code_ids.filtered(lambda line: line.key == '62').base > 0:
            add('warning', 'ppm_rate', self.env._(
                "No PPM rate is set for %(company)s (Settings, Tax Returns): code 62 is zero.", company=company.name))
        for move in self._om_cl_documents(self.date_from, self.date_to, SALE_TYPES + PURCHASE_TYPES):
            origin = move.reversed_entry_id
            if origin and origin.date and origin.date < self.date_from:
                add('info', 'earlier_note', self.env._(
                    "%(move)s corrects %(origin)s of an earlier period: its VAT is declared in this month.",
                    move=move.name, origin=origin.name), move)
            elif not move.l10n_latam_document_type_id and move.journal_id.type in ('sale', 'purchase'):
                add('info', 'no_document_type', self.env._(
                    "%(move)s has no document type: it is counted as an invoice or a credit note.", move=move.name),
                    move)
        if 'om.l10n.cl.rcv.line' in self.env:
            issues = self.env['om.l10n.cl.rcv.line'].search_count([
                ('company_id', 'child_of', company.id), ('period', '=', self.date_from),
                ('match_state', 'in', ('difference', 'sii_only', 'books_only'))])
            if issues:
                add('warning', 'rcv', self.env._("%(count)s documents of the RCV of the month do not match the books.",
                                        count=issues))
        if amounts.get('91', 0.0) > 0 and not self.reference:
            add('info', 'payment', self.env._("The F29 is filed and paid by %(date)s.",
                                     date=self.date_due and fields.Date.to_string(self.date_due)))
        return checks

    def _om_export_data(self):
        data = super()._om_export_data()
        data['labels'].update(vat=self.env._("RUT"), reference=self.env._("Folio"),
                              sheet_return=self.env._("Tax Report"))
        data['codes'] = [{'line': line.form_line or '', 'count_code': line.count_code or '', 'count': line.count,
                          'code': line.code or '', 'name': line.name, 'amount': line.amount,
                          'manual': line.is_manual} for line in self.code_ids]
        return data


class OmL10nClF29Box(models.Model):
    _name = 'om.l10n.cl.f29.box'
    _inherit = ['om.tax.return.line.mixin']
    _description = 'Chile F29 Tax Report Line'

    return_id = fields.Many2one('om.l10n.cl.f29', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    state = fields.Selection(related='return_id.state')


class OmL10nClF29Adjustment(models.Model):
    _name = 'om.l10n.cl.f29.adjustment'
    _inherit = ['om.tax.return.adjustment.mixin']
    _description = 'Chile F29 Adjustment'

    return_id = fields.Many2one('om.l10n.cl.f29', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    line_id = fields.Many2one('om.l10n.cl.f29.box', string='Box', required=True, ondelete='cascade',
                              domain="[('return_id', '=', return_id), ('is_input', '=', True)]")

    @api.constrains('line_id', 'return_id')
    def _check_line(self):
        self._om_check_line()


class OmL10nClF29Check(models.Model):
    _name = 'om.l10n.cl.f29.check'
    _inherit = ['om.tax.return.check.mixin']
    _description = 'Chile F29 Check'

    return_id = fields.Many2one('om.l10n.cl.f29', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    return_state = fields.Selection(related='return_id.state', string='Return Status')


class OmL10nClF29Code(models.Model):
    """A code of the F29: the line of the form, the code of the number of documents and its count, the code of the
    amount and the amount (PPM: the base 563 and the rate 115 too)."""
    _name = 'om.l10n.cl.f29.code'
    _description = 'Chile F29 Code'
    _order = 'return_id, sequence, id'

    return_id = fields.Many2one('om.l10n.cl.f29', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='return_id.company_id', store=True)
    currency_id = fields.Many2one(related='return_id.currency_id')
    state = fields.Selection(related='return_id.state')
    sequence = fields.Integer(default=100)
    key = fields.Char(required=True)
    section = fields.Selection(SECTIONS)
    form_line = fields.Char(string='Line')
    count_code = fields.Char()
    count = fields.Integer(string='Documents')
    code = fields.Char()
    name = fields.Char(string='Description', required=True)
    base = fields.Monetary(string='Base (563)')
    rate = fields.Float(string='Rate (115)', digits=(16, 3))
    amount = fields.Monetary()
    computed_amount = fields.Monetary(readonly=True)
    is_total = fields.Boolean(string='Total', readonly=True)
    is_manual = fields.Boolean(string='Edited', readonly=True,
                               help="Changed by hand: the amount is kept when the F29 is computed again.")
    note = fields.Char()

    def _om_computing(self):
        return bool(self.env.context.get('om_tax_return_compute'))

    @api.model_create_multi
    def create(self, vals_list):
        if not self._om_computing():
            raise UserError(self.env._("The codes come from the computation of the F29."))
        return super().create(vals_list)

    def write(self, vals):
        if not self._om_computing():
            if any(line.state == 'filed' for line in self):
                raise UserError(self.env._("A filed return cannot be changed: reset it to draft first."))
            if 'amount' in vals:
                if any(line.is_total or line.section == 'info' for line in self):
                    raise UserError(self.env._("Totals and information lines follow the codes: change the codes "
                                               "instead."))
                result = super().write({**vals, 'is_manual': True})
                self.return_id._om_cl_refresh_totals()
                return result
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_filed(self):
        if not self._om_computing() and any(line.state == 'filed' for line in self):
            raise UserError(self.env._("A filed return cannot be changed: reset it to draft first."))

    def action_reset_to_computed(self):
        for line in self:
            line.with_context(om_tax_return_compute=True).write({'is_manual': False, 'amount': line.computed_amount})
        self.return_id._om_cl_refresh_totals()
        return True
