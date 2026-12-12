import re
from collections import defaultdict

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare
from odoo.tools.binary import BinaryBytes

from . import das2_file
from .res_partner import DAS2_TYPES

# accounts proposed on a first declaration: commissions and brokerage (6221, 6222), fees (6226), other
# remuneration of intermediaries (6228) and copyright royalties (6516) of the Plan Comptable Général
DEFAULT_ACCOUNT_PREFIXES = ('6221', '6222', '6226', '6228', '6516')
# column of an item whose partner has no DAS2 type, by the prefix of its account
ACCOUNT_CATEGORIES = (('6221', 'commissions'), ('6222', 'commissions'), ('651', 'copyright'))
AMOUNT_FIELDS = {key: 'amount_%s' % key for key in das2_file.AMOUNT_KEYS}
CATEGORY_FIELDS = [AMOUNT_FIELDS[key] for key in das2_file.CATEGORY_KEYS]
FLAG_FIELDS = {
    'benefits_nature': (('N', 'benefit_food'), ('L', 'benefit_housing'), ('V', 'benefit_car'),
                        ('A', 'benefit_other'), ('T', 'benefit_ntic')),
    'allowances_method': (('F', 'allowance_flat'), ('R', 'allowance_refund'), ('P', 'allowance_direct')),
    'withholding_rate': (('R', 'withholding_reduced'), ('D', 'withholding_exempt')),
}
EDIT_FIELDS = set(AMOUNT_FIELDS.values()) | {'vat_copyright'} | {
    name for flags in FLAG_FIELDS.values() for _letter, name in flags}
# fields that make a beneficiary "edited by hand": kept when the declaration is computed again
MANUAL_FIELDS = EDIT_FIELDS | {'partner_id', 'is_company', 'siret', 'last_name', 'first_name', 'company_name',
                               'profession'}
PO_BOX = re.compile(r'\b(BP|B\.P\.|BOITE POSTALE|CS|TSA)\s*\d', re.IGNORECASE)


class Das2Declaration(models.Model):
    _name = 'om.l10n.fr.das2'
    _description = 'DAS2 Declaration'
    _inherit = ['mail.thread']
    _order = 'year desc, id desc'
    _check_company_auto = True

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one(
        'res.company', required=True, default=lambda self: self.env.company,
        domain=lambda self: [('id', 'in', self.env.companies.ids)])
    currency_id = fields.Many2one(related='company_id.currency_id')
    year = fields.Integer(
        required=True, default=lambda self: fields.Date.context_today(self).year - 1,
        help="Year in which the sums were paid (calendar year, also for a fiscal year that ends on another date).")
    date_from = fields.Date(compute='_compute_dates', store=True)
    date_to = fields.Date(compute='_compute_dates', store=True)
    state = fields.Selection(
        [('draft', 'Draft'), ('done', 'Declared')], string='Status', default='draft', required=True, tracking=True)
    declaration_type = fields.Selection(
        [('1', 'Fees only (type 1)'), ('4', 'Fees filed apart from a salary file (type 4)')],
        default='1', required=True,
        help="Type of the declaration in the file. Type 1: the company files no salaries in this procedure (salaries "
             "are declared through the DSN) and declares its fees in this file. Type 4: the fees complete a salary "
             "file of type 5 or 6 sent separately.")
    account_ids = fields.Many2many(
        'account.account', string='Accounts', default=lambda self: self._default_account_ids(),
        check_company=True,
        help="Expense accounts whose payments are declared: fees, commissions, brokerage, royalties.")
    threshold = fields.Monetary(
        default=2400.0,
        help="A beneficiary is declared when the sums paid to it in the year are above this amount (2,400 euros "
             "per year and per beneficiary in the notice of the DGFiP).")
    activity = fields.Char(
        size=40, help="Profession or activity of the company, printed in the file (40 characters).")
    contact_name = fields.Char(
        string='Contact Person', default=lambda self: self.env.user.name,
        help="Person in charge of the declaration, printed in the file.")
    contact_phone = fields.Char(default=lambda self: self.env.user.partner_id.phone)
    contact_email = fields.Char(default=lambda self: self.env.user.email)
    file_sequence = fields.Integer(
        string='File Number', compute='_compute_file_sequence', store=True, readonly=False,
        help="Order number of the file in its name: 0 for the first file of the year, 1 for the second...")
    line_ids = fields.One2many('om.l10n.fr.das2.line', 'declaration_id', string='Beneficiaries')
    line_count = fields.Integer(compute='_compute_totals')
    amount_total = fields.Monetary(string='Total Declared', compute='_compute_totals')
    below_count = fields.Integer(string='Beneficiaries Below the Threshold', readonly=True)
    below_amount = fields.Monetary(string='Amount Below the Threshold', readonly=True)
    no_partner_amount = fields.Monetary(string='Paid Without a Partner', readonly=True)
    compute_date = fields.Datetime(string='Computed On', readonly=True)
    check_html = fields.Html(string='Checks', compute='_compute_checks', sanitize=False)
    error_count = fields.Integer(compute='_compute_checks')
    warning_count = fields.Integer(compute='_compute_checks')
    das2_file = fields.Binary(string='DAS2 File', readonly=True, attachment=True, copy=False)
    das2_filename = fields.Char(readonly=True, copy=False)

    # ------------------------------------------------------------------
    # Defaults and computes
    # ------------------------------------------------------------------

    @api.model
    def _default_account_ids(self):
        company = self.env.company
        previous = self.search([('company_id', '=', company.id)], limit=1)
        if previous.account_ids:
            return previous.account_ids
        Account = self.env['account.account'].with_company(company)
        accounts = Account
        for prefix in DEFAULT_ACCOUNT_PREFIXES:
            accounts |= Account.search([('company_ids', 'parent_of', company.id), ('code', '=like', prefix + '%')])
        return accounts

    @api.depends('year', 'company_id')
    def _compute_name(self):
        for declaration in self:
            declaration.name = self.env._("DAS2 %(year)s", year=declaration.year)

    @api.depends('year')
    def _compute_dates(self):
        for declaration in self:
            year = declaration.year or fields.Date.context_today(declaration).year
            declaration.date_from = fields.Date.to_date('%04d-01-01' % year)
            declaration.date_to = fields.Date.to_date('%04d-12-31' % year)

    @api.depends('year', 'company_id')
    def _compute_file_sequence(self):
        for declaration in self:
            domain = [('company_id', '=', declaration.company_id.id), ('year', '=', declaration.year)]
            if declaration.id:
                domain.append(('id', '<', declaration.id))
            declaration.file_sequence = self.search_count(domain)

    @api.depends('line_ids.amount_total')
    def _compute_totals(self):
        for declaration in self:
            declaration.line_count = len(declaration.line_ids)
            declaration.amount_total = sum(declaration.line_ids.mapped('amount_total'))

    @api.depends('line_ids', 'company_id', 'contact_name', 'contact_phone', 'contact_email',
                 'no_partner_amount')
    def _compute_checks(self):
        for declaration in self:
            issues = declaration._om_issues()
            line_issues = [(line, level, message) for line in declaration.line_ids
                           for level, message in line._om_issues()]
            errors = [m for level, m in issues if level == 'error'] + [
                '%s: %s' % (line.partner_id.display_name, m) for line, level, m in line_issues if level == 'error']
            warnings = [m for level, m in issues if level == 'warning'] + [
                '%s: %s' % (line.partner_id.display_name, m) for line, level, m in line_issues if level == 'warning']
            declaration.error_count = len(errors)
            declaration.warning_count = len(warnings)
            html = Markup()
            if errors:
                html += Markup('<p class="text-danger fw-bold">%s</p><ul class="text-danger">') % self.env._(
                    "To fix before the file can be created:")
                for message in errors:
                    html += Markup('<li>%s</li>') % message
                html += Markup('</ul>')
            if warnings:
                html += Markup('<p class="text-warning fw-bold">%s</p><ul>') % self.env._("To check:")
                for message in warnings:
                    html += Markup('<li>%s</li>') % message
                html += Markup('</ul>')
            if not errors and not warnings:
                html = Markup('<p class="text-success fw-bold">%s</p>') % self.env._("All checks passed.")
            declaration.check_html = html

    # ------------------------------------------------------------------
    # Checks
    # ------------------------------------------------------------------

    def _om_company_siret(self):
        return das2_file.digits(self.company_id.l10n_fr_siret)

    def _om_issues(self):
        """Checks of the declaration itself: [(level, message)], 'error' blocks the file."""
        self.ensure_one()
        company = self.company_id
        issues = []
        siret = self._om_company_siret()
        if len(siret) != 14:
            issues.append(('error', self.env._(
                "The SIRET of the company %(company)s is missing or does not have 14 digits.",
                company=company.name)))
        elif not das2_file.siret_valid(siret):
            issues.append(('warning', self.env._("The SIRET of the company %(company)s has an invalid check digit.",
                                        company=company.name)))
        if company.currency_id.name != 'EUR':
            issues.append(('error', self.env._(
                "The amounts are declared in euros: the currency of %(company)s is %(currency)s.",
                company=company.name, currency=company.currency_id.name)))
        if not company.zip or not company.city:
            issues.append(('error', self.env._("The postal code and the city of the company are required.")))
        if not company.street:
            issues.append(('warning', self.env._("The street of the company is missing.")))
        if not company.ape:
            issues.append(('warning', self.env._("The APE code of the company is missing.")))
        if not self.contact_name or not self.contact_phone or not self.contact_email:
            issues.append(('warning', self.env._("Give the name, phone and email of the contact person.")))
        if not self.line_ids:
            issues.append(('error', self.env._("There is no beneficiary to declare: compute the declaration first.")))
        if self.currency_id.compare_amounts(self.no_partner_amount, 0):
            issues.append(('warning', self.env._(
                "%(amount)s paid on the accounts of the declaration have no partner and were left out.",
                amount=self.currency_id.format(self.no_partner_amount))))
        return issues

    # ------------------------------------------------------------------
    # Collection of the sums paid
    # ------------------------------------------------------------------

    def _om_category(self, partner, account):
        if partner.om_das2_type:
            return partner.om_das2_type
        code = account.with_company(self.company_id).code or ''
        return next((category for prefix, category in ACCOUNT_CATEGORIES if code.startswith(prefix)), 'fees')

    def _om_paid(self, term_lines, payment_left=None):
        """Sum paid in the year on payable lines, in company currency: payments, bank entries and other entries
        reconciled with them. Credit notes and exchange differences are not payments.

        Payments registered without a journal entry (no outstanding account on the payment method) and not matched
        with a bank transaction yet count at their date, up to the amount still open on the document;
        ``payment_left`` keeps what is left of each such payment when it covers several documents.
        """
        paid = 0.0
        for line in term_lines:
            parts = [(partial, partial.debit_move_id, 1) for partial in line.matched_debit_ids]
            parts += [(partial, partial.credit_move_id, -1) for partial in line.matched_credit_ids]
            for partial, counterpart, sign in parts:
                move = counterpart.move_id
                if (move.state != 'posted' or move.is_invoice(include_receipts=True) or move.exchange_diff_partial_ids
                        or not self.date_from <= counterpart.date <= self.date_to):
                    continue
                paid += sign * partial.amount
        if payment_left is not None:
            moves = term_lines.move_id
            open_amount = abs(sum(term_lines.mapped('amount_residual')))
            sign = 1 if sum(term_lines.mapped('balance')) < 0 else -1
            payments = moves.matched_payment_ids.filtered(
                lambda pay: not pay.move_id and pay.state == 'paid' and self.date_from <= pay.date <= self.date_to)
            for payment in payments.sorted(lambda pay: (pay.date, pay.id)):
                left = payment_left.setdefault(payment, abs(payment.amount_company_currency_signed))
                amount = min(left, open_amount)
                if amount <= 0:
                    continue
                payment_left[payment] = left - amount
                open_amount -= amount
                paid += sign * amount
        return paid

    def _om_with_taxes(self, line):
        """Amount of a journal item with its taxes, in company currency (the DAS2 declares sums paid with VAT)."""
        if not line.tax_ids:
            return line.balance
        return line.tax_ids.compute_all(
            line.balance, currency=self.company_id.currency_id, handle_price_include=False)['total_included']

    def _om_collect(self):
        """{partner: {'amounts': {category: amount}, 'moves': moves}}, amount paid without a partner."""
        self.ensure_one()
        companies = self.env['res.company'].search([('id', 'child_of', self.company_id.id)]) & self.env.user.company_ids
        env = self.with_context(allowed_company_ids=(self.company_id | companies).ids).env
        items = env['account.move.line'].search([
            ('account_id', 'in', self.account_ids.ids),
            ('parent_state', '=', 'posted'),
            ('company_id', 'in', companies.ids),
            ('date', '<=', self.date_to),
        ])
        result = defaultdict(lambda: {'amounts': defaultdict(float), 'moves': env['account.move']})
        no_partner = 0.0
        payment_left = {}
        moves = items.move_id.sorted(lambda move: (move.date, move.id))
        groups = items.grouped('move_id')
        for move in moves:
            lines = groups[move]
            shares = []  # (partner, item, amount paid in the year)
            if move.is_invoice(include_receipts=True):
                lines = lines.filtered(lambda line: line.display_type == 'product')
                paid = self._om_paid(move.line_ids.filtered(lambda line: line.display_type == 'payment_term'),
                                     payment_left)
                if paid and move.amount_total:
                    shares = [(move.commercial_partner_id, line, paid * line.price_total / move.amount_total)
                              for line in lines]
            else:
                term_lines = move.line_ids.filtered(
                    lambda line: line.account_id.account_type in ('liability_payable', 'asset_receivable'))
                if term_lines:
                    base = -sum(term_lines.mapped('balance'))
                    paid = self._om_paid(term_lines)
                    if paid and base:
                        shares = [((line.partner_id or term_lines.partner_id[:1]).commercial_partner_id, line,
                                   paid * self._om_with_taxes(line) / base) for line in lines]
                elif (self.date_from <= move.date <= self.date_to
                      and move.line_ids.filtered(lambda line: line.account_id.account_type == 'asset_cash')):
                    # an expense paid directly from the bank or the cash journal
                    shares = [(line.partner_id.commercial_partner_id, line, self._om_with_taxes(line))
                              for line in lines]
            for partner, line, amount in shares:
                if not partner:
                    no_partner += amount
                    continue
                if partner.om_das2_excluded:
                    continue
                data = result[partner]
                data['amounts'][self._om_category(partner, line.account_id)] += amount
                data['moves'] |= move
        return result, no_partner

    def action_compute(self):
        for declaration in self:
            if declaration.state != 'draft':
                raise UserError(self.env._("Reset the declaration to draft to compute it again."))
            if not declaration.account_ids:
                raise UserError(self.env._("Choose the accounts of the declaration first."))
            currency = declaration.currency_id
            data, no_partner = declaration._om_collect()
            manual = declaration.line_ids.filtered('is_manual')
            (declaration.line_ids - manual).with_context(om_das2_compute=True).unlink()
            values, below_count, below_amount = [], 0, 0.0
            for partner, item in data.items():
                if partner in manual.partner_id:
                    continue
                amounts = {key: currency.round(amount) for key, amount in item['amounts'].items()}
                total = sum(amounts.values())
                if currency.compare_amounts(total, 0) <= 0:
                    continue
                if float_compare(total, declaration.threshold, precision_rounding=currency.rounding) <= 0:
                    below_count += 1
                    below_amount += total
                    continue
                values.append({
                    'declaration_id': declaration.id,
                    'partner_id': partner.id,
                    'move_ids': [(6, 0, item['moves'].ids)],
                    **{AMOUNT_FIELDS[key]: amount for key, amount in amounts.items()},
                })
            self.env['om.l10n.fr.das2.line'].with_context(om_das2_compute=True).create(values)
            declaration.write({
                'below_count': below_count,
                'below_amount': below_amount,
                'no_partner_amount': currency.round(no_partner),
                'compute_date': fields.Datetime.now(),
                'das2_file': False,
                'das2_filename': False,
            })
        return True

    # ------------------------------------------------------------------
    # File, states, report
    # ------------------------------------------------------------------

    def _om_address(self, partner):
        return {
            'street': partner.street, 'street2': partner.street2, 'zip': partner.zip, 'city': partner.city,
            'country_code': partner.country_id.code, 'country_name': partner.country_id.name,
        }

    def _om_file_text(self):
        self.ensure_one()
        errors = [message for level, message in self._om_issues() if level == 'error']
        errors += ['%s: %s' % (line.partner_id.display_name, message)
                   for line in self.line_ids for level, message in line._om_issues() if level == 'error']
        if errors:
            raise UserError(self.env._("The DAS2 file cannot be created:\n%(errors)s", errors='\n'.join(errors)))
        company = self.company_id
        declarer = {
            'siret': self._om_company_siret(), 'name': company.name, 'ape': company.ape, 'activity': self.activity,
            'year': self.year, 'type': self.declaration_type, 'address': self._om_address(company.partner_id),
            'contact_name': self.contact_name, 'contact_phone': self.contact_phone,
            'contact_email': self.contact_email,
        }
        try:
            return das2_file.build_file(declarer, [line._om_file_values() for line in self.line_ids])
        except das2_file.FileError as error:
            raise UserError(self.env._("The DAS2 file cannot be created: %(error)s", error=error)) from None

    def action_generate_file(self):
        self.ensure_one()
        text = self._om_file_text()
        now = fields.Datetime.context_timestamp(self, fields.Datetime.now())
        name = das2_file.file_name(self.year, self._om_company_siret()[:9], self.file_sequence, now)
        self.write({'das2_file': BinaryBytes(text.encode('utf-8'), name), 'das2_filename': name})
        return True

    def action_done(self):
        for declaration in self:
            if not declaration.das2_file:
                raise UserError(self.env._("Create the DAS2 file before marking the declaration as declared."))
        self.write({'state': 'done'})
        return True

    def action_draft(self):
        self.write({'state': 'draft'})
        return True

    def action_print(self):
        return self.env.ref('om_l10n_fr_das2.action_report_das2').report_action(self)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_declared(self):
        if any(declaration.state == 'done' for declaration in self):
            raise UserError(self.env._("A declared DAS2 cannot be deleted: reset it to draft first."))

    def _om_report_columns(self):
        """(key, label) of the amount columns used by at least one beneficiary."""
        labels = dict(DAS2_TYPES)
        labels.update({'allowances': self.env._("Allowances"), 'benefits': self.env._("Benefits in Kind"),
                       'withholding': self.env._("Withholding Tax")})
        return [(key, labels[key]) for key in das2_file.AMOUNT_KEYS
                if any(line[AMOUNT_FIELDS[key]] for line in self.line_ids)]

    def _om_report_total(self, key):
        return sum(das2_file.euros(line[AMOUNT_FIELDS[key]]) for line in self.line_ids)


class Das2Line(models.Model):
    _name = 'om.l10n.fr.das2.line'
    _description = 'DAS2 Beneficiary'
    _order = 'declaration_id, id'
    _check_company_auto = True

    declaration_id = fields.Many2one('om.l10n.fr.das2', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='declaration_id.company_id', store=True)
    currency_id = fields.Many2one(related='declaration_id.currency_id')
    state = fields.Selection(related='declaration_id.state')
    partner_id = fields.Many2one(
        'res.partner', string='Beneficiary', required=True, check_company=True,
        domain="[('parent_id', '=', False)]")
    is_company = fields.Boolean(string='Legal Entity', compute='_compute_beneficiary', store=True, readonly=False)
    siret = fields.Char(string='SIRET', size=14, compute='_compute_beneficiary', store=True, readonly=False)
    last_name = fields.Char(size=30, compute='_compute_beneficiary', store=True, readonly=False)
    first_name = fields.Char(string='First Names', size=20, compute='_compute_beneficiary', store=True,
                             readonly=False)
    company_name = fields.Char(size=50, compute='_compute_beneficiary', store=True,
                               readonly=False)
    profession = fields.Char(size=30, compute='_compute_beneficiary', store=True,
                             readonly=False)
    amount_fees = fields.Monetary(string='Fees')
    amount_commissions = fields.Monetary(string='Commissions')
    amount_brokerage = fields.Monetary(string='Brokerage')
    amount_rebates = fields.Monetary(string='Rebates')
    amount_attendance = fields.Monetary(string='Attendance Fees')
    amount_copyright = fields.Monetary(string='Copyright Royalties')
    amount_inventor = fields.Monetary(string='Inventor Royalties')
    amount_other = fields.Monetary(string='Other Remuneration')
    amount_allowances = fields.Monetary(string='Allowances and Refunds')
    amount_benefits = fields.Monetary(string='Benefits in Kind')
    amount_withholding = fields.Monetary(
        string='Withholding Tax', help="Tax withheld for a beneficiary living outside France.")
    vat_copyright = fields.Monetary(
        string='Net VAT on Copyright', help="Net VAT paid to the Treasury for the author, included in the royalties.")
    benefit_food = fields.Boolean(string='Food')
    benefit_housing = fields.Boolean(string='Housing')
    benefit_car = fields.Boolean(string='Car')
    benefit_other = fields.Boolean(string='Other Benefits')
    benefit_ntic = fields.Boolean(string='IT Equipment')
    allowance_flat = fields.Boolean(string='Flat-rate Allowance')
    allowance_refund = fields.Boolean(string='Refund of Actual Costs')
    allowance_direct = fields.Boolean(string='Paid Directly by the Company')
    withholding_reduced = fields.Boolean(string='Reduced Rate')
    withholding_exempt = fields.Boolean(string='Exemption (Tax Treaty)')
    amount_total = fields.Monetary(string='Total', compute='_compute_amount_total', store=True)
    move_ids = fields.Many2many('account.move', string='Entries', readonly=True)
    is_manual = fields.Boolean(
        string='Edited', default=lambda self: not self.env.context.get('om_das2_compute'),
        help="Added or changed by hand: kept when the declaration is computed again.")
    issues = fields.Text(compute='_compute_issues')
    has_error = fields.Boolean(compute='_compute_issues')
    has_warning = fields.Boolean(compute='_compute_issues')

    @api.depends('partner_id')
    def _compute_beneficiary(self):
        for line in self:
            partner = line.partner_id.commercial_partner_id
            line.is_company = partner.is_company
            line.siret = das2_file.digits(partner.l10n_fr_siret)[:14] or False
            line.profession = partner.om_das2_profession
            if partner.is_company:
                line.company_name = partner.name
                line.last_name = line.first_name = False
            else:
                line.company_name = False
                line.last_name, line.first_name = self._om_split_name(partner.name or '')

    @api.model
    def _om_split_name(self, name):
        """(last name, first names) of a person: "Last, First", capitals for the last name, or the last word."""
        if ',' in name:
            last, first = name.split(',', 1)
            return last.strip(), first.strip() or False
        words = name.split()
        if len(words) < 2:
            return name.strip() or False, False
        upper = [word for word in words if word.isupper() and len(word) > 1]
        if upper and len(upper) < len(words):
            return ' '.join(upper), ' '.join(word for word in words if word not in upper)
        return words[-1], ' '.join(words[:-1])

    @api.depends(*CATEGORY_FIELDS)
    def _compute_amount_total(self):
        for line in self:
            line.amount_total = sum(line[name] for name in CATEGORY_FIELDS)

    @api.depends('partner_id', 'is_company', 'siret', 'last_name', 'first_name', 'company_name', 'profession',
                 *EDIT_FIELDS)
    def _compute_issues(self):
        for line in self:
            issues = line._om_issues()
            line.issues = '\n'.join(message for _level, message in issues) or False
            line.has_error = any(level == 'error' for level, _message in issues)
            line.has_warning = bool(issues) and not line.has_error

    def _om_issues(self):
        """Checks of a beneficiary: [(level, message)], 'error' blocks the file."""
        self.ensure_one()
        country = self.partner_id.country_id.code
        french = not country or country in das2_file.FRANCE
        issues = self._om_identity_issues(french) + self._om_address_issues(country, french)
        if not self.profession:
            issues.append(('warning', self.env._("The profession is missing.")))
        return issues + self._om_amount_issues()

    def _om_identity_issues(self, french):
        issues = []
        if self.is_company:
            if not self.company_name:
                issues.append(('error', self.env._("The company name is missing.")))
            elif french and not self.siret:
                issues.append(('warning', self.env._("The SIRET is missing.")))
        else:
            if not self.last_name:
                issues.append(('error', self.env._("The last name is missing.")))
            if not self.first_name:
                issues.append(('error', self.env._("The first name is missing.")))
        if self.siret and not das2_file.siret_valid(self.siret):
            issues.append(('warning', self.env._("The SIRET must have 14 digits with a valid check digit.")))
        return issues

    def _om_address_issues(self, country, french):
        partner = self.partner_id
        issues = []
        if not country:
            issues.append(('warning', self.env._(
                "The country is missing: the address is written as a French address.")))
        if french:
            if not re.fullmatch(r'\d{5}', partner.zip or '') or partner.zip.startswith('00'):
                issues.append(('error', self.env._("The postal code must have 5 digits.")))
            if not partner.street:
                issues.append(('warning', self.env._("The street is missing.")))
            elif PO_BOX.search(partner.street) and not re.match(r'\s*\d', partner.street):
                issues.append(('warning', self.env._("A PO box alone is not enough: give the street.")))
        if not partner.city:
            issues.append(('error', self.env._("The city is missing.")))
        return issues

    def _om_amount_issues(self):
        issues = []
        amounts = [self[name] for name in AMOUNT_FIELDS.values()] + [self.vat_copyright]
        if any(self.currency_id.compare_amounts(amount, 0) < 0 for amount in amounts):
            issues.append(('error', self.env._("Amounts cannot be negative.")))
        elif not any(das2_file.euros(self[name]) for name in AMOUNT_FIELDS.values() if name != 'amount_withholding'):
            issues.append(('error', self.env._("No amount to declare.")))
        if self.amount_allowances and not (self.allowance_flat or self.allowance_refund or self.allowance_direct):
            issues.append(('warning', self.env._("Say how the allowances and refunds are paid.")))
        if self.amount_benefits and not (self.benefit_food or self.benefit_housing or self.benefit_car
                                         or self.benefit_other or self.benefit_ntic):
            issues.append(('warning', self.env._("Give the nature of the benefits in kind.")))
        if self.vat_copyright and not self.amount_copyright:
            issues.append(('warning', self.env._("Net VAT on copyright is given without copyright royalties.")))
        return issues

    def _om_file_values(self):
        self.ensure_one()
        values = {
            'siret': self.siret,
            'last_name': self.last_name if not self.is_company else '',
            'first_name': self.first_name if not self.is_company else '',
            'company_name': self.company_name if self.is_company else '',
            'profession': self.profession,
            'address': self.declaration_id._om_address(self.partner_id),
            'amounts': {key: self[name] for key, name in AMOUNT_FIELDS.items()},
            'vat_copyright': self.vat_copyright,
        }
        for key, flags in FLAG_FIELDS.items():
            values[key] = ''.join(letter for letter, name in flags if self[name])
        return values

    def _om_euros(self, key):
        return das2_file.euros(self[AMOUNT_FIELDS[key]])

    def _om_check_editable(self):
        if not self.env.context.get('om_das2_compute') and any(line.state == 'done' for line in self):
            raise UserError(self.env._("A declared DAS2 cannot be changed: reset it to draft first."))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._om_check_editable()
        return lines

    def write(self, vals):
        self._om_check_editable()
        if not self.env.context.get('om_das2_compute') and MANUAL_FIELDS.intersection(vals):
            vals = {**vals, 'is_manual': True}
        return super().write(vals)

    def unlink(self):
        self._om_check_editable()
        return super().unlink()

    def action_view_moves(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Entries of %(partner)s", partner=self.partner_id.display_name),
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.move_ids.ids)],
            'context': {'create': False},
        }
