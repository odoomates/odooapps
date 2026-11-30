import logging
import re

from odoo import api, fields, models, Command, _
from odoo.exceptions import UserError
from odoo.osv import expression
from odoo.tools.sql import escape_psql
from odoo.addons.base.models.res_bank import sanitize_account_number

from .tools import lock_rows

_logger = logging.getLogger(__name__)

# a token of the transaction label worth looking for in the references of the open items:
# at least 4 characters with at least one digit, e.g. INV/2026/00012, RF18539007547034 or 000123
REFERENCE_TOKEN = re.compile(r'[A-Za-z0-9][A-Za-z0-9/\-_.]{2,}[A-Za-z0-9]')

SCORE_AMOUNT = 50
SCORE_REFERENCE = 40
SCORE_PARTNER = 20
SCORE_PARTNER_NAME = 10
SCORE_WRONG_DIRECTION = -30
SCORE_SUGGESTED = 60
SCORE_PERFECT = 90


class AccountBankStatementLine(models.Model):
    _inherit = 'account.bank.statement.line'

    om_auto_processed = fields.Boolean(
        string='Automatic Reconciliation Tried', copy=False, default=False,
        help='Technical: the automatic reconciliation already looked at this transaction.')

    @api.model_create_multi
    def create(self, vals_list):
        st_lines = super().create(vals_list)
        st_lines.filtered(lambda st_line: not st_line.partner_id
                          and st_line.company_id.om_reconcile_find_partner)._om_set_detected_partners()
        if any(st_lines.company_id.mapped('om_reconcile_auto')):
            cron = self.env.ref('om_account_reconcile.ir_cron_auto_reconcile', raise_if_not_found=False)
            if cron:
                cron._trigger()
        return st_lines

    def om_action_reconcile(self):
        """ Open the reconciliation screen on this transaction. """
        self.ensure_one()
        return self.journal_id.om_action_open_bank_reconciliation(state='all', st_line_id=self.id)

    # -------------------------------------------------------------------------
    # Partner
    # -------------------------------------------------------------------------

    def _om_set_detected_partners(self):
        """ Set the partner of the transactions found by `_om_detect_partner`. """
        cache = {}
        for st_line in self:
            partner = st_line._om_detect_partner(cache)
            if partner:
                st_line.partner_id = partner

    def _om_detect_partner(self, cache=None):
        """ :return: the partner of the transaction, only when it is certain: the one partner owning the bank
        account of the other party, the one company with exactly the name written by the bank, the one partner of
        the open invoice or bill whose number or payment reference is in the reference of the transaction, or the
        same partner from several of them. Nothing when several partners fit, or when they point to different
        partners: a wrong partner is worse than none.

        :param dict cache: the partners already found, for transactions handled together
        """
        self.ensure_one()
        cache = {} if cache is None else cache
        partners = (self._om_partners_by_account(cache) | self._om_partners_by_name(cache)
                    | self._om_partners_by_reference())
        return partners if len(partners) == 1 else self.env['res.partner']

    def _om_partners_by_account(self, cache):
        """ :return: the partners owning the bank account of the other party, a contact counting as its company """
        sanitized = sanitize_account_number(self.account_number or '')
        if not sanitized:
            return self.env['res.partner']
        key = ('account', sanitized, self.company_id.id)
        if key not in cache:
            PartnerBank = self.env['res.partner.bank']
            cache[key] = PartnerBank.search(expression.AND([
                [('sanitized_acc_number', '=', sanitized), ('partner_id.active', '=', True)],
                ['|', ('company_id', '=', False), ('company_id', 'in', self.company_id.ids)],
            ])).partner_id.commercial_partner_id
        return cache[key]

    def _om_partners_by_name(self, cache):
        """ :return: the companies with exactly the name written by the bank, ignoring case and extra spaces. A
        person is never matched by name only, as different people often have the same name. """
        Partner = self.env['res.partner']
        words = (self.partner_name or '').split()
        if not words:
            return Partner
        name = ' '.join(words).casefold()
        key = ('name', name, self.company_id.id)
        if key not in cache:
            # the words in this order, whatever the spaces between them; the exact name is checked below
            pattern = '%' + '%'.join(escape_psql(word) for word in words) + '%'
            companies = Partner.search(expression.AND([
                [('name', '=ilike', pattern), ('is_company', '=', True)],
                ['|', ('company_id', '=', False), ('company_id', 'in', self.company_id.ids)],
            ]))
            cache[key] = companies.filtered(lambda partner: ' '.join((partner.name or '').split()).casefold() == name)
        return cache[key]

    def _om_partners_by_reference(self):
        """ :return: the partners of the open invoices and bills whose number or payment reference is a reference
        written on the transaction """
        tokens = self._om_reference_tokens()
        if not tokens:
            return self.env['res.partner']
        moves = self.env['account.move'].search([
            ('move_type', 'in', self.env['account.move'].get_invoice_types(include_receipts=True)),
            ('state', '=', 'posted'),
            ('payment_state', 'in', ('not_paid', 'partial')),
            ('company_id', 'child_of', self.company_id.root_id.id),
            ('partner_id', '!=', False),
            '|', ('name', 'in', list(tokens)), ('payment_reference', 'in', list(tokens)),
        ])
        return moves.commercial_partner_id

    # -------------------------------------------------------------------------
    # Access
    # -------------------------------------------------------------------------

    def _om_check_access(self):
        # the same users as the ones allowed to change bank transactions
        if not self.env.su and not self.env.user.has_group('account.group_account_user'):
            raise UserError(_('Only accountants can reconcile transactions.'))

    # -------------------------------------------------------------------------
    # Amounts
    # -------------------------------------------------------------------------

    def _om_currencies(self):
        """ :return: (transaction currency, company currency) """
        _trans_amount, trans_currency, _journal_amount, _journal_currency, _company_amount, company_currency = \
            self._get_accounting_amounts_and_currencies()
        return trans_currency, company_currency

    def _om_rate(self):
        """ Rate of the bank between the transaction currency and the company currency. """
        trans_amount, _trans_currency, _journal_amount, _journal_currency, company_amount, _company_currency = \
            self._get_accounting_amounts_and_currencies()
        return abs(trans_amount) / abs(company_amount) if company_amount else 1.0

    def _om_to_transaction_amount(self, currency, amount_currency, balance):
        """ Express a journal item amount in the transaction currency, using the bank rate. """
        trans_currency, _company_currency = self._om_currencies()
        if currency == trans_currency:
            return amount_currency
        return self._prepare_counterpart_amounts_using_st_line_rate(
            self.company_id.currency_id, balance, balance)['amount_currency']

    def _om_tolerance(self):
        """ Payment tolerance of the company, in the transaction currency. """
        tolerance = self.company_id.om_reconcile_tolerance
        if not tolerance:
            return 0.0
        return abs(self._prepare_counterpart_amounts_using_st_line_rate(
            self.company_id.currency_id, tolerance, tolerance)['amount_currency'])

    def _om_amount_matches(self, aml, residual):
        """ Whether the open item covers `residual` (a journal item amount in transaction currency): exactly, its
        discounted amount within the early payment discount, within the payment tolerance, or for an item in
        another currency within the foreign currency tolerance. """
        trans_currency, _company_currency = self._om_currencies()
        aml_amount = self._om_to_transaction_amount(aml.currency_id, aml.amount_residual_currency, aml.amount_residual)
        if trans_currency.compare_amounts(aml_amount, residual) == 0:
            return True
        if aml.currency_id != trans_currency \
                and aml.currency_id.compare_amounts(aml.amount_residual_currency, residual) == 0:
            return True
        if self._om_early_discount_amls(aml, residual):
            return True
        if (aml_amount > 0) != (residual > 0):
            return False
        difference = abs(abs(aml_amount) - abs(residual))
        if difference <= self._om_tolerance() + trans_currency.rounding / 2:
            return True
        fx_tolerance = self.company_id.om_reconcile_fx_tolerance
        return bool(fx_tolerance and aml.currency_id != trans_currency
                    and difference <= abs(residual) * fx_tolerance / 100.0)

    def _om_early_discount_amls(self, amls, to_cover):
        """ The items paid with their early payment discount: the transaction, dated within the discount date of
        their invoices, pays exactly their discounted amount, in their currency, and nothing was paid on them yet.

        :param to_cover: what the counterparts have to cover, as a journal item amount in transaction currency
        :return: the items, or an empty recordset when the discount does not apply
        """
        AccountMoveLine = self.env['account.move.line']
        trans_currency, _company_currency = self._om_currencies()
        if not amls or trans_currency.is_zero(to_cover):
            return AccountMoveLine
        for aml in amls:
            if aml.display_type != 'payment_term' or not aml.discount_date \
                    or aml.currency_id != trans_currency \
                    or aml.currency_id.compare_amounts(aml.amount_residual_currency, aml.amount_currency) != 0 \
                    or not aml._is_eligible_for_early_payment_discount(trans_currency, self.date):
                return AccountMoveLine
        # what is left to cover has the sign of the open items it is matched with
        discounted = sum(amls.mapped('discount_amount_currency'))
        if trans_currency.compare_amounts(discounted, to_cover) != 0 \
                or trans_currency.compare_amounts(discounted, sum(amls.mapped('amount_residual_currency'))) == 0:
            return AccountMoveLine
        return amls

    # -------------------------------------------------------------------------
    # Lines of a reconciliation
    # -------------------------------------------------------------------------

    def _om_prepare_match_line_vals(self, aml, amount=None):
        """ Counterpart of an open journal item.

        :param amount: part of the residual amount of `aml` to reconcile, in the currency of `aml` and positive;
                       the whole residual amount by default.
        """
        self.ensure_one()
        trans_currency, company_currency = self._om_currencies()
        residual_currency = aml.amount_residual_currency
        residual = aml.amount_residual
        if amount is not None and aml.currency_id.compare_amounts(abs(amount), abs(residual_currency)) < 0:
            ratio = abs(amount) / abs(residual_currency)
            residual_currency = aml.currency_id.round(residual_currency * ratio)
            residual = company_currency.round(residual * ratio)

        if aml.currency_id == trans_currency:
            currency = trans_currency
            amounts = self._prepare_counterpart_amounts_using_st_line_rate(
                trans_currency, -residual, -residual_currency)
        elif aml.currency_id == company_currency:
            currency = trans_currency
            amounts = self._prepare_counterpart_amounts_using_st_line_rate(company_currency, -residual, -residual)
        else:
            # an item in a third currency keeps its currency, converted at the date of the transaction
            currency = aml.currency_id
            amounts = {
                'amount_currency': -residual_currency,
                'balance': company_currency.round(
                    aml.currency_id._convert(-residual_currency, company_currency, self.company_id, self.date)),
            }
        return {
            'name': aml.name or aml.move_id.name,
            'account_id': aml.account_id.id,
            'partner_id': aml.partner_id.id,
            'currency_id': currency.id,
            **amounts,
        }

    def _om_prepare_writeoff_lines_vals(self, writeoff):
        """ Journal items of a counterpart typed by the user or coming from a reconciliation model.

        :param writeoff: dictionary with
            account_id, amount (transaction currency, positive for a debit), label, partner_id,
            tax_ids, tax_included, analytic_distribution, reconcile_model_id
        """
        self.ensure_one()
        AccountTax = self.env['account.tax']
        company = self.company_id
        trans_currency, _company_currency = self._om_currencies()
        amount = writeoff['amount']
        account = self.env['account.account'].browse(writeoff['account_id'])
        partner = self.env['res.partner'].browse(writeoff.get('partner_id') or [])
        taxes = self.env['account.tax'].browse(writeoff.get('tax_ids') or [])
        analytic_distribution = writeoff.get('analytic_distribution') or False
        common = {
            'name': writeoff.get('label') or self.payment_ref,
            'partner_id': partner.id,
            'currency_id': trans_currency.id,
            'reconcile_model_id': writeoff.get('reconcile_model_id') or False,
        }
        if not taxes:
            amounts = self._prepare_counterpart_amounts_using_st_line_rate(trans_currency, None, amount)
            return [{**common, 'account_id': account.id, 'analytic_distribution': analytic_distribution, **amounts}]

        # the taxes computation of Odoo 16, as the bank reconciliation of its Enterprise edition calls it: the base
        # amount is signed (a debit is positive), the price included taxes only count when the amount includes them
        tax_use = taxes[0].type_tax_use
        tax_included = bool(writeoff.get('tax_included'))
        base_line = AccountTax._convert_to_tax_base_line_dict(
            None,
            partner=partner,
            currency=trans_currency,
            taxes=taxes,
            price_unit=amount,
            quantity=1.0,
            account=account,
            analytic_distribution=analytic_distribution,
            price_subtotal=amount,
            is_refund=(tax_use == 'sale' and amount > 0) or (tax_use == 'purchase' and amount < 0),
            handle_price_include=tax_included,
            extra_context={'force_price_include': True} if tax_included else None,
        )
        tax_results = AccountTax._compute_taxes([base_line], include_caba_tags=True)

        def amounts_of(amount_currency):
            return {
                'amount_currency': amount_currency,
                'balance': self._prepare_counterpart_amounts_using_st_line_rate(
                    trans_currency, None, amount_currency)['balance'],
            }

        lines_vals = []
        for _base_line, to_update in tax_results['base_lines_to_update']:
            lines_vals.append({
                **common,
                'account_id': account.id,
                'analytic_distribution': analytic_distribution,
                'tax_ids': [Command.set(taxes.ids)],
                'tax_tag_ids': to_update['tax_tag_ids'],
                **amounts_of(to_update['price_subtotal']),
            })
        for tax_line_vals in tax_results['tax_lines_to_add']:
            if not tax_line_vals['tax_amount']:
                continue
            repartition_line = self.env['account.tax.repartition.line'].browse(
                tax_line_vals['tax_repartition_line_id'])
            lines_vals.append({
                **common,
                'name': repartition_line.tax_id.name,
                'account_id': tax_line_vals['account_id'],
                'analytic_distribution': tax_line_vals['analytic_distribution'],
                'tax_repartition_line_id': repartition_line.id,
                'tax_ids': tax_line_vals['tax_ids'],
                'tax_tag_ids': tax_line_vals['tax_tag_ids'],
                'group_tax_id': tax_line_vals['tax_id'] if tax_line_vals['tax_id'] != repartition_line.tax_id.id
                else False,
                **amounts_of(tax_line_vals['tax_amount']),
            })
        return lines_vals

    def _om_prepare_proposal_lines(self, proposal):
        """ :return: list of (journal item values, matched journal item or empty recordset) """
        self.ensure_one()
        AccountMoveLine = self.env['account.move.line']
        trans_currency, _company_currency = self._om_currencies()
        lines = []
        # what the counterparts still have to cover, as a journal item amount in transaction currency
        to_cover = -self.amount_residual
        # the direction of the transaction: once covered, what is left to cover is 0, not the other way round
        cover_sign = 1 if to_cover > 0 else -1
        matches = proposal.get('matches') or []
        # invoices paid with their early payment discount are matched in full, the discount being booked below
        discounted = AccountMoveLine
        if matches and not proposal.get('writeoffs') and all(match.get('amount') is None for match in matches):
            discounted = self._om_early_discount_amls(
                AccountMoveLine.browse([match['aml_id'] for match in matches]), -self.amount_residual)
        for match in matches:
            aml = AccountMoveLine.browse(match['aml_id'])
            amount = match.get('amount')
            if aml in discounted:
                vals = self._om_prepare_match_line_vals(aml)
                to_cover += self._om_to_transaction_amount(
                    self.env['res.currency'].browse(vals['currency_id']), vals['amount_currency'], vals['balance'])
                lines.append((vals, aml))
                continue
            aml_amount = self._om_to_transaction_amount(aml.currency_id, aml.amount_residual_currency,
                                                        aml.amount_residual)
            left = max(to_cover * cover_sign, 0.0)
            if amount is None and not trans_currency.is_zero(aml_amount) and (aml_amount > 0) == (cover_sign > 0) \
                    and trans_currency.compare_amounts(abs(aml_amount), left) > 0:
                if trans_currency.is_zero(left):
                    # nothing left to cover: a line of zero cannot be reconciled
                    continue
                # by default an item is only matched up to the amount of the transaction
                amount = aml.currency_id.round(abs(aml.amount_residual_currency) * left / abs(aml_amount))
            vals = self._om_prepare_match_line_vals(aml, amount)
            to_cover += self._om_to_transaction_amount(
                self.env['res.currency'].browse(vals['currency_id']), vals['amount_currency'], vals['balance'])
            lines.append((vals, aml))
        if discounted:
            _remaining_trans, open_balance = self._om_remaining(lines)
            discount_values = self.env['account.move']._get_invoice_counterpart_amls_for_early_payment_discount(
                [{'aml': aml, 'amount_currency': -aml.amount_residual_currency, 'balance': -aml.amount_residual}
                 for aml in discounted],
                open_balance,
            )
            for values_list in discount_values.values():
                lines.extend((vals, AccountMoveLine) for vals in values_list)
        for writeoff in proposal.get('writeoffs') or []:
            if self.company_id.currency_id.is_zero(writeoff.get('amount') or 0.0):
                continue
            lines.extend((vals, AccountMoveLine) for vals in self._om_prepare_writeoff_lines_vals(writeoff))
        return lines

    def _om_check_matches(self, amls):
        for aml in amls:
            if aml.reconciled:
                raise UserError(_('The journal item %s is already reconciled.', aml.display_name))
            if aml.parent_state != 'posted':
                raise UserError(
                    _('The journal entry %s must be posted before being reconciled.', aml.move_id.display_name))
            if (not aml.account_id.reconcile
                    and aml.account_id.account_type not in ('asset_cash', 'liability_credit_card')):
                raise UserError(_('The account %s does not allow reconciliation.', aml.account_id.display_name))
            if aml.move_id == self.move_id:
                raise UserError(_('A transaction cannot be matched with itself.'))
            if aml.company_id.root_id != self.company_id.root_id:
                raise UserError(_('The journal item %s belongs to another company.', aml.display_name))

    def _om_remaining(self, lines):
        """ Amount left on the suspense account once `lines` are added, in transaction and company currency.
        The existing counterparts of an earlier partial reconciliation are kept. """
        self.ensure_one()
        liquidity_lines, _suspense_lines, other_lines = self._seek_for_lines()
        trans_currency, company_currency = self._om_currencies()
        trans_amount, _trans_currency, _journal_amount, _journal_currency, company_amount, _company_currency = \
            self._get_accounting_amounts_and_currencies()
        remaining_trans = -trans_amount
        remaining_balance = -sum(liquidity_lines.mapped('balance'))
        for line in other_lines:
            remaining_trans -= self._om_to_transaction_amount(line.currency_id, line.amount_currency, line.balance)
            remaining_balance -= line.balance
        for vals, _aml in lines:
            currency = self.env['res.currency'].browse(vals['currency_id'])
            remaining_trans -= self._om_to_transaction_amount(currency, vals['amount_currency'], vals['balance'])
            remaining_balance -= vals['balance']
        return trans_currency.round(remaining_trans), company_currency.round(remaining_balance)

    # -------------------------------------------------------------------------
    # Reconciliation
    # -------------------------------------------------------------------------

    def _om_reconcile(self, proposal):
        """ Replace the suspense line of the transaction by the counterparts of `proposal` and reconcile them
        with the matched journal items. What is not covered stays on the suspense account.

        :param proposal: dictionary with
            partner_id: partner to set on the transaction (optional)
            matches: list of {'aml_id', 'amount' (optional, see `_om_prepare_match_line_vals`)}
            writeoffs: list of dictionaries (see `_om_prepare_writeoff_lines_vals`)
        """
        self.ensure_one()
        self._om_check_access()
        if not lock_rows(self):
            raise UserError(_('This transaction is being reconciled by someone else, please try again in a moment.'))
        if self.is_reconciled:
            raise UserError(_('The transaction %s is already reconciled.', self.display_name))

        if proposal.get('partner_id') and proposal['partner_id'] != self.partner_id.id:
            self.partner_id = proposal['partner_id']

        lines = self._om_prepare_proposal_lines(proposal)
        if not lines:
            raise UserError(_('Select journal items to match or add a counterpart first.'))
        matched_amls = self.env['account.move.line'].union(*[aml for _vals, aml in lines])
        self._om_check_matches(matched_amls)
        remaining_trans, remaining_balance = self._om_remaining(lines)

        _liquidity_lines, suspense_lines, other_lines = self._seek_for_lines()
        trans_currency, company_currency = self._om_currencies()
        # the suspense item of another transaction, e.g. a payment and its reversal: both suspense items are
        # matched together, as a counterpart on the suspense account would give the entry a second suspense line
        suspense_matches = matched_amls.filtered(lambda aml: aml.account_id == self.journal_id.suspense_account_id)
        if suspense_matches:
            if (len(lines) != len(suspense_matches) or other_lines or len(suspense_lines) != 1
                    or not (trans_currency.is_zero(remaining_trans) and company_currency.is_zero(remaining_balance))):
                raise UserError(_('A transaction matched with the suspense item of another transaction, such as a '
                                  'payment and its reversal, must cancel it out exactly, with no other item.'))
            (suspense_lines + suspense_matches).reconcile()
            self.invalidate_recordset(['is_reconciled', 'amount_residual'])
            self._om_after_reconcile(proposal)
            return True

        move = self.move_id.with_context(skip_readonly_check=True, check_move_validity=False, force_delete=True)
        AccountMoveLine = self.env['account.move.line'].with_context(skip_readonly_check=True,
                                                                     check_move_validity=False)
        new_lines = AccountMoveLine.create([{**vals, 'move_id': move.id} for vals, _aml in lines])
        suspense_lines.with_context(force_delete=True, skip_readonly_check=True, check_move_validity=False).unlink()
        if not (trans_currency.is_zero(remaining_trans) and company_currency.is_zero(remaining_balance)):
            AccountMoveLine.create({
                'move_id': move.id,
                'name': self.payment_ref,
                'account_id': self.journal_id.suspense_account_id.id,
                'partner_id': self.partner_id.id,
                'currency_id': trans_currency.id,
                'amount_currency': remaining_trans,
                'balance': remaining_balance,
            })
        with self.move_id._check_balanced({'records': self.move_id}):
            pass

        plan = [line + aml for line, (_vals, aml) in zip(new_lines, lines) if aml]
        if plan:
            # Odoo 16 has no _reconcile_plan(): each group is reconciled on its own
            for group in plan:
                group.reconcile()
        self.invalidate_recordset(['is_reconciled', 'amount_residual'])
        self._om_after_reconcile(proposal)
        return True

    def _om_after_reconcile(self, proposal):
        """ Count the models used, and learn a rule from a transaction booked by hand on one account. """
        writeoffs = proposal.get('writeoffs') or []
        RecoModel = self.env['account.reconcile.model'].sudo()
        used = RecoModel.browse({writeoff['reconcile_model_id'] for writeoff in writeoffs
                                 if writeoff.get('reconcile_model_id')})
        for model in used.exists():
            model.om_use_count += 1
        typed = [writeoff for writeoff in writeoffs if not writeoff.get('reconcile_model_id')]
        if not proposal.get('matches') and len(typed) == 1 and len(writeoffs) == 1:
            try:
                with self.env.cr.savepoint():
                    RecoModel._om_learn_from(self, typed[0])
            except Exception as error:  # noqa: BLE001 - learning must never stop a reconciliation
                _logger.warning("No rule learned from transaction %s: %s", self.id, error)

    def _om_undo(self):
        self._om_check_access()
        self.action_undo_reconciliation()
        return True

    # -------------------------------------------------------------------------
    # Candidates
    # -------------------------------------------------------------------------

    def _om_reference_tokens(self):
        self.ensure_one()
        texts = [self.payment_ref or '', self.ref or '', self.narration and str(self.narration) or '']
        tokens = set()
        for text in texts:
            for token in REFERENCE_TOKEN.findall(text):
                if any(char.isdigit() for char in token):
                    tokens.add(token)
        return tokens

    def _om_has_check_numbers(self):
        """ Whether the payments carry a cheque number (Community cheque printing installed). """
        return 'check_number' in self.env['account.payment']._fields

    def _om_candidates_domain(self):
        self.ensure_one()
        return self._get_default_amls_matching_domain()

    def _om_search_candidates(self, search=None, limit=40, offset=0):
        """ Open journal items for the manual search of the reconciliation screen. """
        self.ensure_one()
        domain = self._om_candidates_domain()
        if search:
            search = search.strip()
            text_domain = ['|', '|', '|', '|',
                           ('move_id.name', 'ilike', search), ('ref', 'ilike', search), ('name', 'ilike', search),
                           ('move_id.payment_reference', 'ilike', search), ('partner_id.name', 'ilike', search)]
            if self._om_has_check_numbers():
                text_domain = ['|', ('payment_id.check_number', 'ilike', search)] + text_domain
            try:
                number = float(search.replace(',', ''))
            except ValueError:
                number = None
            if number is not None:
                text_domain = ['|', '|', ('amount_residual', 'in', (number, -number)),
                               ('amount_residual_currency', 'in', (number, -number))] + text_domain
            domain += text_domain
        return self.env['account.move.line'].search(domain, order='date_maturity, date, id', limit=limit, offset=offset)

    def _om_scored_candidates(self, limit=20):
        """ Open journal items likely to be the counterpart of the transaction, best first.

        :return: list of (journal item, score)
        """
        self.ensure_one()
        AccountMoveLine = self.env['account.move.line']
        base_domain = self._om_candidates_domain()
        trans_currency, company_currency = self._om_currencies()
        residual = -self.amount_residual  # what the counterparts must cover, as a journal item amount

        candidates = AccountMoveLine
        partner = self.partner_id.commercial_partner_id
        if partner:
            candidates |= AccountMoveLine.search(base_domain + [('partner_id', 'child_of', partner.id)],
                                                 order='date_maturity, date, id', limit=200)
        tokens = self._om_reference_tokens()
        if tokens:
            token_domain = []
            for token in tokens:
                token_domain = (['|'] + token_domain if token_domain else []) + [
                    '|', '|', ('move_id.name', 'ilike', token), ('move_id.payment_reference', 'ilike', token),
                    ('ref', 'ilike', token)]
            if self._om_has_check_numbers():
                token_domain = ['|', ('payment_id.check_number', 'in', list(tokens))] + token_domain
            candidates |= AccountMoveLine.search(base_domain + token_domain, limit=200)
        if not trans_currency.is_zero(residual):
            candidates |= AccountMoveLine.search(base_domain + [
                '|', ('amount_residual_currency', '=', residual), ('amount_residual', '=', residual),
            ], limit=200)

        scored = []
        normalized_label = (self.payment_ref or '').upper().replace(' ', '')
        has_check_numbers = self._om_has_check_numbers()
        for aml in candidates:
            score = 0
            if not trans_currency.is_zero(residual) and self._om_amount_matches(aml, residual):
                score += SCORE_AMOUNT
            references = [aml.move_id.name, aml.move_id.payment_reference, aml.ref]
            if has_check_numbers:
                references.append(aml.payment_id.check_number)
            if any(reference and len(reference) > 3 and reference.upper().replace(' ', '') in normalized_label
                   for reference in references):
                score += SCORE_REFERENCE
            if partner and aml.partner_id.commercial_partner_id == partner:
                score += SCORE_PARTNER
            elif not partner and self.partner_name and aml.partner_id and \
                    self.partner_name.strip().lower() in aml.partner_id.name.lower():
                score += SCORE_PARTNER_NAME
            if residual and aml.amount_residual and (residual > 0) != (aml.amount_residual > 0):
                score += SCORE_WRONG_DIRECTION
            scored.append((aml, score))
        scored.sort(key=lambda item: (-item[1], item[0].date_maturity or item[0].date, item[0].id))
        return scored[:limit]

    def _om_suggested_proposal(self):
        """ Journal items proposed for the transaction: the best candidate, or the oldest open items of the
        partner whose total is exactly the amount of the transaction. """
        self.ensure_one()
        scored = self._om_scored_candidates()
        if not scored:
            return {}
        best, best_score = scored[0]
        if best_score >= SCORE_SUGGESTED:
            return {'matches': [{'aml_id': best.id}], 'score': best_score}

        trans_currency, _company_currency = self._om_currencies()
        residual = -self.amount_residual
        partner = self.partner_id.commercial_partner_id
        if partner and residual:
            total = 0.0
            selected = []
            same_direction = [aml for aml, _score in scored
                              if aml.partner_id.commercial_partner_id == partner
                              and (aml.amount_residual > 0) == (residual > 0)]
            same_direction.sort(key=lambda aml: (aml.date_maturity or aml.date, aml.id))
            for aml in same_direction:
                total += self._om_to_transaction_amount(aml.currency_id, aml.amount_residual_currency,
                                                        aml.amount_residual)
                selected.append(aml)
                comparison = trans_currency.compare_amounts(abs(total), abs(residual))
                if comparison == 0 and len(selected) > 1:
                    return {'matches': [{'aml_id': aml.id} for aml in selected], 'score': SCORE_SUGGESTED}
                if comparison > 0:
                    break
        return {}

    # -------------------------------------------------------------------------
    # Automatic reconciliation
    # -------------------------------------------------------------------------

    def _om_auto_reconcile(self):
        """ Apply the partner mappings, the automatic reconciliation models, the perfect matches and the exact
        matches with the open items of the partner.

        :return: the reconciled transactions
        """
        reconciled = self.browse()
        models = self.env['account.reconcile.model'].search([
            ('company_id', 'in', self.company_id.ids),
        ])
        for st_line in self:
            try:
                with self.env.cr.savepoint():
                    if st_line._om_auto_reconcile_one(models):
                        reconciled |= st_line
            except Exception as error:  # noqa: BLE001 - one transaction must not stop the others
                _logger.warning("Automatic reconciliation of transaction %s failed: %s", st_line.id, error)
        (self - reconciled).filtered(lambda line: not line.om_auto_processed).om_auto_processed = True
        reconciled.om_auto_processed = True
        return reconciled

    def _om_auto_reconcile_one(self, models):
        self.ensure_one()
        if self.is_reconciled:
            return False
        company_models = models.filtered(lambda model: model.company_id == self.company_id)
        # Odoo 18: the partner mapping lines of the matching rules give the partner of the transaction
        if not self.partner_id:
            for model in company_models.filtered('partner_mapping_line_ids'):
                partner = model._om_is_applicable(self) and model._om_get_mapped_partner(self)
                if partner:
                    self.partner_id = partner
                    break
        # the models validated automatically: a button is only applied by hand, and a counterpart model
        # creating an invoice or a bill is left to the core
        for model in company_models.filtered(
                lambda model: model.auto_reconcile and (
                    model.rule_type == 'invoice_matching'
                    or model.rule_type == 'writeoff_suggestion')):
            if not model._om_is_applicable(self):
                continue
            proposal = model._om_get_proposal(self)
            if proposal and self._om_is_complete(proposal):
                self._om_reconcile(proposal)
                if model.to_check:
                    # Odoo 16 marks the entries to check, where 19 schedules an activity
                    self.move_id.to_check = True
                return True
        if self.company_id.om_reconcile_auto:
            scored = self._om_scored_candidates(limit=2)
            perfect = [aml for aml, score in scored if score >= SCORE_PERFECT]
            if len(perfect) == 1:
                proposal = self._om_complete_within_tolerance({'matches': [{'aml_id': perfect[0].id}]})
                if proposal:
                    self._om_reconcile(proposal)
                    return True
            elif not perfect:
                proposal = self._om_exact_partner_proposal()
                if proposal and self._om_is_complete(proposal):
                    self._om_reconcile(proposal)
                    return True
        return False

    def _om_exact_partner_proposal(self):
        """ Journal items of the partner of the transaction certain enough to be reconciled automatically, in the
        currency of the transaction and in its direction:

        - the one payment registered on the journal of the transaction, still on its outstanding account, whose open
          amount is exactly the amount of the transaction;
        - else, when no single open item of the partner matches the amount, the oldest open receivable or payable
          items of the partner whose total is exactly the amount of the transaction.

        :return: a proposal, or an empty dictionary
        """
        self.ensure_one()
        AccountMoveLine = self.env['account.move.line']
        trans_currency, _company_currency = self._om_currencies()
        residual = -self.amount_residual  # what the counterparts must cover, as a journal item amount
        partner = self.partner_id.commercial_partner_id
        if not partner or trans_currency.is_zero(residual):
            return {}
        partner_domain = self._om_candidates_domain() + [('partner_id', 'child_of', partner.id)]

        same_amount = AccountMoveLine.search(partner_domain + [
            '|', ('amount_residual_currency', '=', residual), ('amount_residual', '=', residual),
        ])
        payments = same_amount.filtered(
            lambda aml: aml.currency_id == trans_currency
            and trans_currency.compare_amounts(aml.amount_residual_currency, residual) == 0
            and aml.payment_id.journal_id == self.journal_id
            and aml.account_id == aml.payment_id.outstanding_account_id)
        if len(payments) == 1:
            return {'matches': [{'aml_id': payments.id}]}
        if same_amount:
            return {}

        open_items = AccountMoveLine.search(partner_domain + [
            ('account_id.account_type', 'in', ('asset_receivable', 'liability_payable')),
            ('amount_residual_currency', '>' if residual > 0 else '<', 0.0),
        ], order='date_maturity, date, id', limit=200)
        if any(self._om_amount_matches(aml, residual) for aml in open_items):
            return {}
        total = 0.0
        selected = AccountMoveLine
        for aml in open_items:
            if aml.currency_id != trans_currency:
                return {}
            total += aml.amount_residual_currency
            selected |= aml
            comparison = trans_currency.compare_amounts(abs(total), abs(residual))
            if comparison == 0:
                return {'matches': [{'aml_id': aml.id} for aml in selected]} if len(selected) > 1 else {}
            if comparison > 0:
                break
        return {}

    def _om_complete_within_tolerance(self, proposal):
        """ :return: a proposal reconciling the transaction in full, or None: the items closed in full when they cover
        it exactly, or within the payment tolerance with the difference written off to the payment difference
        account; else the proposal itself when it is complete (e.g. an early payment discount). """
        trans_currency, company_currency = self._om_currencies()
        AccountMoveLine = self.env['account.move.line']
        # the items in full: an invoice paid a little less than its amount is closed, not left open by the difference
        full = {**proposal, 'matches': [
            {**match, 'amount': abs(AccountMoveLine.browse(match['aml_id']).amount_residual_currency)}
            for match in proposal.get('matches') or []
        ]}
        remaining_trans, remaining_balance = self._om_remaining(self._om_prepare_proposal_lines(full))
        if trans_currency.is_zero(remaining_trans) and company_currency.is_zero(remaining_balance):
            return full
        account = self.company_id.om_reconcile_tolerance_account_id
        tolerance = self._om_tolerance()
        if account and tolerance and abs(remaining_trans) <= tolerance + trans_currency.rounding / 2:
            full['writeoffs'] = [*(proposal.get('writeoffs') or []), {
                'account_id': account.id,
                'amount': remaining_trans,
                'label': _('Payment difference'),
                'partner_id': self.partner_id.id,
            }]
            if self._om_is_complete(full):
                return full
        return proposal if self._om_is_complete(proposal) else None

    def _om_is_complete(self, proposal):
        remaining_trans, remaining_balance = self._om_remaining(self._om_prepare_proposal_lines(proposal))
        trans_currency, company_currency = self._om_currencies()
        return trans_currency.is_zero(remaining_trans) and company_currency.is_zero(remaining_balance)

    @api.model
    def _om_cron_auto_reconcile(self, batch_size=500):
        companies = self.env['res.company'].search([('om_reconcile_auto', '=', True)])
        st_lines = self.search([
            ('company_id', 'in', companies.ids),
            ('om_auto_processed', '=', False),
            ('is_reconciled', '=', False),
        ], order='date, id', limit=batch_size)
        st_lines._om_auto_reconcile()
        if len(st_lines) == batch_size:
            self.env.ref('om_account_reconcile.ir_cron_auto_reconcile')._trigger()
