import re
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_amount, format_date

# the days of bank transactions looked at for a settlement, before today
SETTLEMENT_LOOKBACK_DAYS = 62
# the longest period of card transactions one settlement covers
SETTLEMENT_MAX_PERIOD_DAYS = 40


def _normalize(text):
    """ :return: the text in lower case, letters and digits only, one space between the words """
    return ' '.join(re.sub(r'[\W_]+', ' ', text or '').casefold().split())


# the shortest label taken as the start of a longer one
LABEL_PREFIX_MIN_SIZE = 6


def _labels_match(labels, other_labels):
    """ Whether two sets of normalized labels name the same transaction: one label equal to the other, or its
    start, a bank file cutting the long labels short """
    for label in labels:
        for other in other_labels:
            short, long = sorted((label, other), key=len)
            if short == long or (len(short) >= LABEL_PREFIX_MIN_SIZE and long.startswith(short)):
                return True
    return False


class BankFeedCardSettlement(models.Model):
    """ The monthly debit of a deferred debit card on the bank journal, matched with the card transactions it
    pays. Confirmed, both statement lines are booked on the liquidity transfer account and reconciled together:
    the expenses stay in the card journal, the debit is a transfer between the two journals. """
    _name = 'bank.feed.card.settlement'
    _description = 'Deferred Debit Card Settlement'
    _inherit = ['mail.thread']
    _order = 'date desc, id desc'
    _check_company_auto = True

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one(related='card_journal_id.company_id', store=True, index=True)
    card_journal_id = fields.Many2one(
        'account.journal', string='Card Journal', required=True, index=True, ondelete='cascade', check_company=True)
    bank_journal_id = fields.Many2one(
        'account.journal', string='Bank Journal', required=True, ondelete='cascade', check_company=True)
    currency_id = fields.Many2one('res.currency', compute='_compute_currency_id')
    bank_line_id = fields.Many2one(
        'account.bank.statement.line', string='Debit on the Bank Journal', required=True, index=True,
        ondelete='cascade')
    date = fields.Date(related='bank_line_id.date', store=True, string='Debit Date')
    amount = fields.Monetary(string='Debit', currency_field='currency_id', readonly=True,
                             help="The amount the bank debited, as a positive amount.")
    card_line_ids = fields.Many2many(
        'account.bank.statement.line', 'bank_feed_card_settlement_line_rel', 'settlement_id', 'line_id',
        string='Card Transactions', readonly=True)
    card_total = fields.Monetary(string='Card Total', currency_field='currency_id', readonly=True,
                                 help="The total of the card transactions of the period, as a positive amount.")
    difference = fields.Monetary(string='Difference', currency_field='currency_id', readonly=True)
    period_start = fields.Date(string='Period From', readonly=True)
    period_end = fields.Date(string='Period To', readonly=True)
    card_line_id = fields.Many2one(
        'account.bank.statement.line', string='Settlement on the Card Journal', readonly=True,
        index='btree_not_null', ondelete='set null',
        help="The statement line of the card journal receiving the payment of the bank.")
    counterpart_created = fields.Boolean(
        readonly=True, help="The statement line of the card journal was created by the settlement.")
    state = fields.Selection([
        ('suggested', 'To Confirm'),
        ('mismatch', 'Amount Differs'),
        ('done', 'Booked'),
        ('dismissed', 'Dismissed'),
    ], string='Status', required=True, default='suggested', readonly=True, tracking=True)
    ambiguous = fields.Boolean(
        readonly=True, help="Several periods or cards match the debit: check the transactions before confirming.")
    note = fields.Text(readonly=True)

    @api.depends('card_journal_id', 'bank_line_id.date')
    def _compute_name(self):
        for settlement in self:
            settlement.name = '%s - %s' % (settlement.card_journal_id.name or '',
                                           format_date(self.env, settlement.bank_line_id.date))

    @api.depends('card_journal_id')
    def _compute_currency_id(self):
        for settlement in self:
            journal = settlement.card_journal_id
            settlement.currency_id = journal.currency_id or journal.company_id.currency_id

    # -------------------------------------------------------------------------
    # Matching
    # -------------------------------------------------------------------------

    @api.model
    def _card_journals_for(self, journals):
        """ :return: the deferred debit card journals among ``journals`` or settled from them """
        return self.env['account.journal'].sudo().search([
            ('bank_feed_settlement_journal_id', '!=', False),
            '|', ('id', 'in', journals.ids), ('bank_feed_settlement_journal_id', 'in', journals.ids),
        ])

    @api.model
    def _find_settlements(self, card_journals):
        """ Look on the bank journal of each deferred debit card for the debits paying the card, and suggest
        (or book, when the card books automatically) the settlements.

        :return: the settlements created or updated
        """
        result = self.browse()
        today = fields.Date.context_today(self)
        Line = self.env['account.bank.statement.line'].sudo()
        for bank_journal in card_journals.bank_feed_settlement_journal_id:
            cards = card_journals.filtered(lambda journal: journal.bank_feed_settlement_journal_id == bank_journal)
            handled = self.sudo().search([
                ('bank_journal_id', '=', bank_journal.id), ('state', 'in', ('suggested', 'done', 'dismissed')),
            ]).bank_line_id
            debits = Line.search([
                ('journal_id', '=', bank_journal.id),
                ('amount', '<', 0),
                ('date', '>=', today - timedelta(days=SETTLEMENT_LOOKBACK_DAYS)),
                ('move_id.state', '=', 'posted'),
                ('is_reconciled', '=', False),
                ('bank_feed_pending', '=', False),
                ('id', 'not in', handled.ids),
            ], order='date, id')
            pools = {}
            for debit in debits:
                result |= self.sudo()._match_debit(debit, cards, pools)
        return result

    def _unsettled_card_lines(self, card_journal, date_to):
        """ :return: ``(lines, fixed_start)``: the card transactions no booked or suggested settlement covers, up
        to ``date_to``, after the period of the last booked settlement (``fixed_start`` then True) """
        Settlement = self.sudo()
        taken = Settlement.search([('card_journal_id', '=', card_journal.id), ('state', 'in', ('suggested', 'done'))])
        last = taken.filtered(lambda settlement: settlement.state == 'done' and settlement.period_end) \
            .sorted('period_end')[-1:]
        date_from = (last.period_end + timedelta(days=1)) if last else \
            date_to - timedelta(days=SETTLEMENT_LOOKBACK_DAYS + SETTLEMENT_MAX_PERIOD_DAYS)
        lines = self.env['account.bank.statement.line'].sudo().search([
            ('journal_id', '=', card_journal.id),
            ('date', '>=', date_from),
            ('date', '<=', date_to),
            ('move_id.state', '=', 'posted'),
            ('bank_feed_pending', '=', False),
            ('id', 'not in', (taken.card_line_ids | taken.card_line_id).ids),
        ], order='date, id')
        return lines, bool(last)

    def _candidate_periods(self, card_journal, debit, pools=None):
        """ :param dict pools: the unsettled card transactions per card, read once for all the debits of a run
        :return: ``(matches, closest)``: the periods of unsettled card transactions whose total equals the
        debit within the tolerance, the best first, and the longest period ending last in the window (for the
        notice of a mismatch). A period is ``(start, end, lines, total)`` with the total as a positive amount. """
        pools = {} if pools is None else pools
        if card_journal.id not in pools:
            pools[card_journal.id] = self._unsettled_card_lines(card_journal, fields.Date.context_today(self))
        pool, fixed_start = pools[card_journal.id]
        lines = pool.filtered(lambda line: line.date <= debit.date)
        currency = card_journal.currency_id or card_journal.company_id.currency_id
        window = timedelta(days=card_journal.bank_feed_settlement_days)
        dates = sorted(set(lines.mapped('date')))
        if not dates:
            return [], None
        daily = dict.fromkeys(dates, 0.0)
        for line in lines:
            daily[line.date] += line.amount
        cumulated = [0.0]
        for date in dates:
            cumulated.append(cumulated[-1] + daily[date])
        target = -debit.amount
        tolerance = card_journal.bank_feed_settlement_tolerance

        def period(first, last):
            start, end = dates[first], dates[last]
            return (start, end, lines.filtered(lambda line: start <= line.date <= end),
                    currency.round(-(cumulated[last + 1] - cumulated[first])))

        matches = []
        closest = None
        for last, end in enumerate(dates):
            if not debit.date - window <= end <= debit.date:
                continue
            firsts = [0] if fixed_start else [
                first for first in range(last + 1) if (end - dates[first]).days <= SETTLEMENT_MAX_PERIOD_DAYS]
            for first in firsts:
                total = currency.round(-(cumulated[last + 1] - cumulated[first]))
                if not currency.is_zero(total) and currency.compare_amounts(abs(total - target), tolerance) <= 0:
                    matches.append(period(first, last))
            if firsts:
                closest = (firsts[0], last)
        # the latest end first, then the longest period
        matches.sort(key=lambda match: (match[1], -match[0].toordinal()), reverse=True)
        return matches, (period(*closest) if closest else None)

    def _label_matches(self, card_journal, debit):
        pattern = _normalize(card_journal.bank_feed_settlement_label)
        if not pattern:
            return None
        texts = [_normalize(debit.payment_ref), _normalize(debit.move_id.ref)]
        return any(pattern in text for text in texts if text)

    def _match_debit(self, debit, cards, pools=None):
        """ Suggest, book or report the settlement of ``debit`` by one of ``cards``

        :return: the settlement created, or an empty recordset
        """
        found = []
        mismatch = None
        for card in cards:
            label = self._label_matches(card, debit)
            if label is False:
                continue
            matches, closest = self._candidate_periods(card, debit, pools)
            if matches:
                found.append((card, matches))
            elif label and closest:
                mismatch = mismatch or (card, closest)
        stale = self.search([('bank_line_id', '=', debit.id), ('state', '=', 'mismatch')])
        if not found:
            if not mismatch:
                stale.unlink()
                return self.browse()
            card, (start, end, lines, total) = mismatch
            currency = card.currency_id or card.company_id.currency_id
            values = {
                'card_journal_id': card.id,
                'bank_journal_id': debit.journal_id.id,
                'bank_line_id': debit.id,
                'amount': -debit.amount,
                'card_line_ids': [fields.Command.set(lines.ids)],
                'card_total': total,
                'difference': currency.round(-debit.amount - total),
                'period_start': start,
                'period_end': end,
                'state': 'mismatch',
                'note': self.env._(
                    'The debit of %(debit)s on %(bank)s does not equal the card total of %(total)s (%(start)s to '
                    '%(end)s): the difference is %(difference)s. Nothing was booked: check the card transactions '
                    '(missing, pending or entered twice) or book the debit by hand.',
                    debit=format_amount(self.env, -debit.amount, currency), bank=debit.journal_id.display_name,
                    total=format_amount(self.env, total, currency), start=format_date(self.env, start),
                    end=format_date(self.env, end),
                    difference=format_amount(self.env, -debit.amount - total, currency)),
            }
            # reported once, and again only when the amounts change
            changed = not stale or currency.compare_amounts(stale[:1].difference, values['difference'])
            if stale:
                stale[:1].write(values)
                (stale - stale[:1]).unlink()
                settlement = stale[:1]
            else:
                settlement = self.create(values)
            if changed:
                settlement._log_on_bank_feed('warning', settlement.note)
            return settlement
        stale.unlink()
        card, matches = found[0]
        start, end, lines, total = matches[0]
        distinct = {frozenset(period[2].ids) for period in matches}
        ambiguous = len(found) > 1 or len(distinct) > 1
        currency = card.currency_id or card.company_id.currency_id
        settlement = self.create({
            'card_journal_id': card.id,
            'bank_journal_id': debit.journal_id.id,
            'bank_line_id': debit.id,
            'amount': -debit.amount,
            'card_line_ids': [fields.Command.set(lines.ids)],
            'card_total': total,
            'difference': currency.round(-debit.amount - total),
            'period_start': start,
            'period_end': end,
            'ambiguous': ambiguous,
            'note': self.env._('Several periods or cards match this debit: check the card transactions before '
                               'confirming.') if ambiguous else False,
        })
        if pools is not None:
            pools.pop(card.id, None)  # its transactions are taken now
        if card.bank_feed_settlement_mode == 'auto' and not ambiguous:
            try:
                with self.env.cr.savepoint():
                    settlement._book()
                return settlement
            except UserError as error:
                self.env.invalidate_all()
                settlement.note = self.env._('Not booked automatically: %s', error)
        if settlement.state == 'suggested':
            settlement._log_on_bank_feed('info', self.env._(
                'The debit of %(debit)s on %(date)s looks like the settlement of the card %(card)s: confirm it in '
                'Card Settlements.', debit=format_amount(self.env, -debit.amount, currency),
                date=format_date(self.env, debit.date), card=card.display_name))
        return settlement

    def _log_on_bank_feed(self, level, message):
        """ Write the message in the sync log of the bank feed of the bank journal, when it has one """
        for settlement in self:
            account = settlement.bank_journal_id.sudo().bank_feed_account_ids[:1] \
                or settlement.card_journal_id.sudo().bank_feed_account_ids[:1]
            if account:
                account.connection_id._log(level, message, account=account)

    # -------------------------------------------------------------------------
    # Booking
    # -------------------------------------------------------------------------

    def action_confirm(self):
        """ Book the suggested settlements as transfers between the bank and the card journals """
        self.env['bank.feed.connection']._check_manager()
        self.check_access('write')
        for settlement in self.sudo():
            settlement._book()
        return True

    def action_dismiss(self):
        """ Not a settlement: forget the suggestion or the notice, the debit is not suggested again """
        self.env['bank.feed.connection']._check_manager()
        self.check_access('write')
        for settlement in self.sudo():
            if settlement.state == 'done':
                raise UserError(self.env._('Undo the booked settlement %s instead.', settlement.display_name))
            settlement.state = 'dismissed'
        return True

    def action_undo(self):
        """ Undo a booked settlement: both statement lines go back to the suspense account, the line created on
        the card journal is removed """
        self.env['bank.feed.connection']._check_manager()
        self.check_access('write')
        for settlement in self.sudo().filtered(lambda settlement: settlement.state == 'done'):
            card_line = settlement.card_line_id
            (settlement.bank_line_id | card_line).action_undo_reconciliation()
            if settlement.counterpart_created and card_line and not card_line.bank_feed_transaction_id:
                settlement.card_line_id = False
                card_line.unlink()
            settlement.write({'state': 'dismissed', 'counterpart_created': False})
            settlement.message_post(body=self.env._('Settlement undone.'))
            settlement._check_feed_balances()
        return True

    def action_open_bank_line(self):
        self.ensure_one()
        return self.bank_line_id.move_id._get_records_action()

    def _check_still_valid(self):
        """ Check that the debit and the card transactions are as when the settlement was found """
        self.ensure_one()
        if self.state != 'suggested':
            raise UserError(self.env._('The settlement %s is not waiting for a confirmation.', self.display_name))
        debit = self.bank_line_id
        if debit.is_reconciled or debit.move_id.state != 'posted':
            raise UserError(self.env._('The debit of %s is already reconciled.', self.display_name))
        taken = self.search([
            ('id', '!=', self.id), ('card_journal_id', '=', self.card_journal_id.id), ('state', '=', 'done'),
        ])
        if self.card_line_ids & (taken.card_line_ids | taken.card_line_id):
            raise UserError(self.env._(
                'Some card transactions of %s are already in another settlement.', self.display_name))
        currency = self.currency_id
        total = currency.round(-sum(self.card_line_ids.exists().mapped('amount')))
        if len(self.card_line_ids.exists()) != len(self.card_line_ids) or currency.compare_amounts(
                abs(total - (-debit.amount)), self.card_journal_id.bank_feed_settlement_tolerance) > 0:
            raise UserError(self.env._(
                'The card transactions or the debit of %s changed: the amounts no longer match.', self.display_name))

    def _find_card_counterpart(self):
        """ :return: the credit on the card journal for the debit (the payment of the card as reported by the
        bank), not settled yet, or an empty recordset """
        debit = self.bank_line_id
        window = timedelta(days=self.card_journal_id.bank_feed_settlement_days)
        taken = self.search([('card_journal_id', '=', self.card_journal_id.id), ('state', 'in', ('suggested', 'done')),
                             ('id', '!=', self.id)])
        candidates = self.env['account.bank.statement.line'].sudo().search([
            ('journal_id', '=', self.card_journal_id.id),
            ('amount', '>', 0),
            ('date', '>', self.period_end),
            ('date', '<=', debit.date + window),
            ('move_id.state', '=', 'posted'),
            ('is_reconciled', '=', False),
            ('bank_feed_pending', '=', False),
            ('id', 'not in', (self.card_line_ids | taken.card_line_ids | taken.card_line_id).ids),
        ], order='date, id')
        return candidates.filtered(lambda line: self.currency_id.compare_amounts(line.amount, -debit.amount) == 0)[:1]

    def _book(self):
        """ Book the settlement: the debit of the bank journal and the credit of the card journal go to the
        liquidity transfer account of the company, and are reconciled together """
        self.ensure_one()
        self._check_still_valid()
        debit = self.bank_line_id
        company = self.card_journal_id.company_id
        transfer_account = company.transfer_account_id
        if not transfer_account:
            raise UserError(self.env._('Set the liquidity transfer account of %s first.', company.display_name))
        if not transfer_account.reconcile:
            raise UserError(self.env._('The liquidity transfer account %s must allow reconciliation.',
                                       transfer_account.display_name))
        card_line = self._find_card_counterpart()
        created = not card_line
        if created:
            card_line = self.env['account.bank.statement.line'].sudo().with_company(company).create({
                'journal_id': self.card_journal_id.id,
                'date': debit.date,
                'amount': -debit.amount,
                'payment_ref': self.env._('Card settlement from %s', debit.journal_id.name),
            })
        transfer_lines = self.env['account.move.line']
        for st_line in debit | card_line:
            _liquidity, suspense, other = st_line._seek_for_lines()
            if len(suspense) != 1 or other:
                raise UserError(self.env._('The statement line %s is already partly booked.', st_line.display_name))
            suspense.with_context(skip_readonly_check=True).write({'account_id': transfer_account.id})
            transfer_lines |= suspense
        transfer_lines.reconcile()
        self.write({'state': 'done', 'card_line_id': card_line.id, 'counterpart_created': created,
                    'ambiguous': False})
        currency = self.currency_id
        message = self.env._(
            'Settlement of %(amount)s booked as a transfer from %(bank)s to %(card)s.',
            amount=format_amount(self.env, self.amount, currency), bank=debit.journal_id.display_name,
            card=self.card_journal_id.display_name)
        self.message_post(body=message)
        self._log_on_bank_feed('info', message)
        self._check_feed_balances()
        return True

    def _check_feed_balances(self):
        """ Compare the balances of the bank feeds of both journals again: the card journal changed """
        accounts = (self.card_journal_id | self.bank_journal_id).sudo().bank_feed_account_ids
        for account in accounts.filtered('has_balance'):
            account._check_balance()
