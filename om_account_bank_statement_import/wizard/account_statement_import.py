import logging
import math
import re
from collections import Counter

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools.sql import escape_like_value
from odoo.addons.base.models.res_partner_bank import sanitize_account_number

from ..parsers import StatementFileError, camt, csv_file, mt940, ofx, qif
from ..parsers.bank_table import Reading

_logger = logging.getLogger(__name__)

# the shortest label taken as the start of a longer one
LABEL_PREFIX_MIN_SIZE = 6


def _normalize(text):
    """ :return: the text in lower case, letters and digits only, one space between the words """
    return ' '.join(re.sub(r'[\W_]+', ' ', text or '').casefold().split())


def _labels_match(label, other):
    """ Whether two normalized labels name the same transaction: equal, or one the start of the other """
    short, long = sorted((label, other), key=len)
    return short == long or (len(short) >= LABEL_PREFIX_MIN_SIZE and long.startswith(short))


class AccountStatementImport(models.TransientModel):
    _name = 'account.statement.import'
    _description = 'Import Bank Statement'

    attachment_ids = fields.Many2many(
        'ir.attachment', string='Files', required=True,
        help="The statement files of your bank: CAMT.053, MT940, OFX, QFX, QIF, CSV or Excel.")
    journal_id = fields.Many2one(
        'account.journal', string='Journal', check_company=True, domain="[('type', 'in', ('bank', 'cash', 'credit'))]",
        help="Leave empty to use the journal of the bank account written in the file.")
    company_id = fields.Many2one('res.company', default=lambda self: self.env.company)
    map_id = fields.Many2one(
        'account.statement.import.map', string='File Map', check_company=True,
        compute='_compute_map_id', store=True, readonly=False,
        help="The columns of the CSV or Excel files of your bank. Not needed for the other formats.")
    date_format = fields.Char(
        string='Date Format',
        help="The format of the dates of a QIF file, such as %d/%m/%Y. Left empty, the day and the month are "
             "told apart from the values themselves.")

    @api.depends('journal_id')
    def _compute_map_id(self):
        for wizard in self:
            wizard.map_id = wizard.journal_id.statement_import_map_id

    # -------------------------------------------------------------------------
    # Parsing
    # -------------------------------------------------------------------------

    def _get_parsers(self):
        """ :return: the parsers of the statement files, in the order they are tried. A module adding a format
        overrides this method. """
        return [camt.parse, ofx.parse, mt940.parse, qif.parse, csv_file.parse]

    def _om_bank_table_readers(self):
        """ :return: the readers of the statements the banks of a country give as a table (Excel, CSV) without a
        file map: instances of ``parsers.bank_table.BankTableReader``, added by the country modules. """
        return []

    def _om_read_bank_tables(self, data, filename):
        """ :return: the statements of the file read by the reader of the country of its bank, or None when no
        reader takes it. When several readers take the file, the one that recognised its bank wins, else the one
        that saw the IBAN or the currency of its country, else the first one. """
        readings = []
        for reader in self._om_bank_table_readers():
            try:
                reading = reader.read(data, filename)
            except StatementFileError as error:
                reading = Reading(reader, 1, error=error)
            except Exception as error:  # noqa: BLE001 the other readers and formats are still tried
                _logger.info("%s is not read by %s: %s", filename, type(reader).__name__, error)
                continue
            if reading:
                readings.append(reading)
        if not readings:
            return None
        best = max(readings, key=lambda reading: reading.confidence)
        if best.error:
            raise UserError(_('The file %(file)s cannot be imported: %(error)s', file=filename, error=best.error))
        return best.statements

    def _parse_file(self, data, filename):
        """ :return: the statements of the file, read by the first parser that recognises it """
        if not self.map_id:
            # the statements of the banks known by the country modules; a file map chosen in the wizard, or set on
            # the journal, reads the file as before
            statements = self._om_read_bank_tables(data, filename)
            if statements:
                return statements
        options = {
            'map': self.map_id._get_map_options() if self.map_id else None,
            'date_format': self.date_format or None,
        }
        errors = []
        for parser in self._get_parsers():
            try:
                statements = parser(data, filename, options)
            except StatementFileError as error:
                raise UserError(_('The file %(file)s cannot be imported: %(error)s', file=filename, error=error))
            except ValueError as error:
                errors.append(str(error))
                continue
            except Exception as error:  # a parser must not break the import of the other files
                _logger.warning("The parser %s failed on %s: %s", parser.__module__, filename, error)
                errors.append(str(error))
                continue
            if statements is not None:
                return statements
        message = _('The format of the file %s is not supported.', filename)
        if errors:
            message += '\n\n' + '\n'.join(errors)
        raise UserError(message)

    # -------------------------------------------------------------------------
    # Import
    # -------------------------------------------------------------------------

    def _find_journal(self, statement, filename):
        """ :return: the journal of a statement: the one of the wizard, or the one of the bank account of the file """
        account_number = (statement.get('account_number') or '').replace(' ', '')
        journal = self.journal_id
        if account_number:
            matching = self._match_journal(statement)
            if matching and journal and matching != journal:
                raise UserError(_(
                    'The file %(file)s is the statement of the account %(account)s, which belongs to the journal '
                    '%(journal)s, not to %(chosen)s.',
                    file=filename, account=account_number, journal=matching.display_name,
                    chosen=journal.display_name,
                ))
            journal = matching or journal
        if not journal:
            raise UserError(_(
                'No journal was found for the account %(account)s of the file %(file)s. Choose a journal, or '
                'write that account number on the bank account of its journal.',
                account=account_number or _('of the file'), file=filename,
            ))
        if journal.type not in ('bank', 'cash', 'credit'):
            raise UserError(_('A statement is imported in a bank, cash or credit card journal, not in %s.',
                              journal.display_name))
        return journal

    def _match_journal(self, statement):
        """ :return: the journal whose bank account is the account number of the statement, or an empty recordset.
        A module adding a format overrides it when the account numbers of its files are written another way. """
        account_number = (statement.get('account_number') or '').replace(' ', '')
        if not account_number:
            return self.env['account.journal']
        journal = self.env['account.journal'].search([
            ('type', 'in', ('bank', 'cash', 'credit')),
            ('company_id', 'in', self.env.companies.ids),
            ('bank_account_id.sanitized_account_number', '=', sanitize_account_number(account_number)),
        ], limit=1)
        if journal:
            return journal
        # the statements of a bank table reader: an IBAN against an account number, masked numbers...
        for reader in self._om_bank_table_readers():
            if statement.get(reader.statement_key):
                return reader.match_journal(statement, self.env['account.journal'].search([
                    ('type', 'in', ('bank', 'cash', 'credit')),
                    ('company_id', 'in', self.env.companies.ids),
                    ('bank_account_id', '!=', False),
                ]))
        return journal

    def _check_currency(self, statement, journal, filename):
        currency_code = (statement.get('currency_code') or '').upper()
        if not currency_code:
            return
        journal_currency = journal.currency_id or journal.company_id.currency_id
        if currency_code != journal_currency.name.upper():
            raise UserError(_(
                'The file %(file)s is in %(file_currency)s, but the journal %(journal)s is in %(currency)s.',
                file=filename, file_currency=currency_code, journal=journal.display_name,
                currency=journal_currency.name,
            ))

    def _get_foreign_currencies(self, transactions, journal, filename):
        """ :return: {ISO code: currency} of the foreign amounts of the transactions that are not in the
        currency of the journal; an unknown or inactive currency is refused """
        journal_currency = journal.currency_id or journal.company_id.currency_id
        codes = {
            (transaction.get('foreign_currency_code') or '').strip().upper() for transaction in transactions
            if transaction.get('amount_currency')
        } - {'', journal_currency.name.upper()}
        if not codes:
            return {}
        currencies = self.env['res.currency'].with_context(active_test=False).search([('name', 'in', list(codes))])
        unknown = codes - set(currencies.mapped('name'))
        if unknown:
            raise UserError(_(
                'The file %(file)s has transactions in the currency %(codes)s, which is unknown. Check the '
                'foreign currency column of the file map, or the ISO code written in the file.',
                file=filename, codes=', '.join(sorted(unknown)),
            ))
        inactive = currencies.filtered(lambda currency: not currency.active)
        if inactive:
            raise UserError(_(
                'The file %(file)s has transactions in %(codes)s. Activate that currency in the settings of '
                'the accounting, then import the file again.',
                file=filename, codes=', '.join(sorted(inactive.mapped('name'))),
            ))
        return {currency.name.upper(): currency for currency in currencies}

    def _foreign_currency_values(self, transaction, currencies):
        """ :return: the foreign currency and the amount in that currency of a statement line, with the
        sign of its amount; nothing when the transaction is in the currency of the journal """
        currency = currencies.get((transaction.get('foreign_currency_code') or '').strip().upper())
        amount_currency = transaction.get('amount_currency')
        if not currency or not amount_currency or not transaction['amount']:
            return {}
        return {
            'foreign_currency_id': currency.id,
            'amount_currency': currency.round(math.copysign(abs(amount_currency), transaction['amount'])),
        }

    def _statement_line_values(self, transaction, journal, statement, currencies=None):
        """ :param dict currencies: the result of ``_get_foreign_currencies``, read for the transaction
        alone when not given """
        if currencies is None:
            currencies = self._get_foreign_currencies([transaction], journal, statement.get('name') or '')
        unique_import_id = transaction.get('unique_import_id')
        if unique_import_id:
            # the same transaction file may be imported in two journals of two companies
            unique_import_id = f'{journal.id}-{unique_import_id}'
        narration = transaction.get('narration')
        # an amount converted by the parser, from a foreign amount and a rate, has more decimals
        journal_currency = journal.currency_id or journal.company_id.currency_id
        return {
            'journal_id': journal.id,
            'date': transaction['date'],
            'payment_ref': transaction['payment_ref'],
            'amount': journal_currency.round(transaction['amount']),
            'unique_import_id': unique_import_id,
            'partner_name': transaction.get('partner_name'),
            'account_number': transaction.get('account_number'),
            'transaction_type': transaction.get('transaction_type'),
            'narration': narration,
            'transaction_details': {
                key: value for key, value in (
                    ('reference', transaction.get('ref')),
                    ('narration', narration),
                    ('import_id', transaction.get('unique_import_id')),
                ) if value
            },
            **self._foreign_currency_values(transaction, currencies),
        }

    def _find_partner(self, account_number, partner_name, company, cache):
        """ :return: the partner of the other party of a transaction, only when it is certain: the one partner
        owning its bank account, the one company with exactly its name, or the same partner from both. Nothing
        when several partners fit, or when the bank account and the name point to different partners: a wrong
        partner is worse than none.

        :param dict cache: the partners already found, by account number and by name, for one import
        """
        partners = (self._find_partners_by_account(account_number, company, cache)
                    | self._find_partners_by_name(partner_name, company, cache))
        return partners if len(partners) == 1 else self.env['res.partner']

    def _find_partners_by_account(self, account_number, company, cache):
        """ :return: the partners owning the bank account, a contact person counting as their company """
        sanitized = sanitize_account_number(account_number or '')
        if not sanitized:
            return self.env['res.partner']
        key = ('account', sanitized, company.id)
        if key not in cache:
            PartnerBank = self.env['res.partner.bank']
            cache[key] = PartnerBank.search(
                Domain('sanitized_account_number', '=', sanitized)
                & Domain('partner_id.active', '=', True)
                & Domain(PartnerBank._check_company_domain(company))
            ).partner_id.commercial_partner_id
        return cache[key]

    def _find_partners_by_name(self, partner_name, company, cache):
        """ :return: the companies with exactly the name written by the bank, ignoring case and extra spaces. A
        person is never matched by name only, as different people often have the same name. """
        Partner = self.env['res.partner']
        words = (partner_name or '').split()
        if not words:
            return Partner
        name = ' '.join(words).casefold()
        key = ('name', name, company.id)
        if key not in cache:
            # the words in this order, whatever the spaces between them; the exact name is checked below
            pattern = '%' + '%'.join(escape_like_value(word) for word in words) + '%'
            companies = Partner.search(
                Domain('name', '=ilike', pattern) & Domain('is_company', '=', True)
                & Domain(Partner._check_company_domain(company))
            )
            cache[key] = companies.filtered(lambda partner: ' '.join((partner.name or '').split()).casefold() == name)
        return cache[key]

    def _set_partners(self, lines_values, journal):
        """ Set the partner of the new statement lines from the bank account number and the name of the
        other party of their transaction, when the file has them. """
        cache = {}
        for line in lines_values:
            if line.get('partner_id') or not (line.get('account_number') or line.get('partner_name')):
                continue
            partner = self._find_partner(line.get('account_number'), line.get('partner_name'),
                                         journal.company_id, cache)
            if partner:
                line['partner_id'] = partner.id

    def _import_statement(self, statement, filename, attachment):
        """ Create the statement of one account of one file, without the transactions already imported.

        :return: (the statement created or an empty recordset, the number of transactions left out)
        """
        journal = self._find_journal(statement, filename)
        self._check_currency(statement, journal, filename)
        transactions = statement.get('transactions') or []
        if not transactions:
            return self.env['account.bank.statement'], 0

        currencies = self._get_foreign_currencies(transactions, journal, filename)
        values = [self._statement_line_values(transaction, journal, statement, currencies)
                  for transaction in transactions]
        import_ids = [line['unique_import_id'] for line in values if line['unique_import_id']]
        already_imported = set(self.env['account.bank.statement.line'].sudo().search_fetch(
            [('unique_import_id', 'in', import_ids)], ['unique_import_id'],
        ).mapped('unique_import_id')) if import_ids else set()
        new_values = [line for line in values
                      if not line['unique_import_id'] or line['unique_import_id'] not in already_imported]
        new_values, feed_lines = self._without_feed_lines(new_values, journal)
        if statement.get('match_by_content'):
            new_values = self._without_lines_in_journal(values, new_values, journal, exclude=feed_lines)
        skipped = len(values) - len(new_values)
        if not new_values:
            return self.env['account.bank.statement'], skipped
        self._set_partners(new_values, journal)

        created = self.env['account.bank.statement'].create({
            'name': statement.get('name') or filename,
            'reference': filename,
            'line_ids': [(0, 0, line) for line in new_values],
            **({'date': statement['date']} if statement.get('date') else {}),
            **({'balance_start': statement['balance_start']} if statement.get('balance_start') is not None else {}),
            **({'balance_end_real': statement['balance_end_real']}
               if statement.get('balance_end_real') is not None else {}),
        })
        attachment.copy({'res_model': 'account.bank.statement', 'res_id': created.id})
        return created, skipped

    def _without_lines_in_journal(self, values, new_values, journal, exclude=None):
        """ The transactions of `new_values` not yet in the journal, told by their date, amount and label, for the
        files whose transactions have no identifier: of n identical transactions of the file, when the journal
        already has m of them, n - m are new, so that genuine identical transactions are still imported.

        :param values: every transaction of the statement
        :param exclude: the statement lines already matched with a transaction of the file
        """
        def key(line):
            return line['date'], line['amount'], line['payment_ref']

        currency = journal.currency_id or journal.company_id.currency_id
        in_journal = Counter(
            (line.date, currency.round(line.amount), line.payment_ref)
            for line in self.env['account.bank.statement.line'].sudo().search_fetch(
                [('journal_id', '=', journal.id), ('date', 'in', list({line['date'] for line in values})),
                 ('id', 'not in', exclude.ids if exclude else [])],
                ['date', 'amount', 'payment_ref'])
        )
        in_file = Counter(key(line) for line in values)
        to_import = {transaction: max(0, count - in_journal[transaction]) for transaction, count in in_file.items()}
        kept = []
        for line in new_values:
            if to_import[key(line)] > 0:
                to_import[key(line)] -= 1
                kept.append(line)
        return kept

    def _without_feed_lines(self, new_values, journal):
        """ The transactions of `new_values` that a bank feed has not brought into the journal yet: a line of the
        feed is the same transaction when it has the same date, amount and label (or the label of one is the start
        of the other, the file cutting the long labels short). Of n identical transactions of the file, when the
        feed brought m of them, n - m are new, so that genuine identical transactions are still imported.

        :return: (the transactions left, the lines of the feed they matched) """
        Line = self.env['account.bank.statement.line'].sudo()
        if 'bank_feed_transaction_id' not in Line._fields or not new_values:
            return new_values, Line
        currency = journal.currency_id or journal.company_id.currency_id
        feed_lines = Line.search_fetch([
            ('journal_id', '=', journal.id), ('bank_feed_transaction_id', '!=', False),
            ('bank_feed_pending', '=', False), ('unique_import_id', '=', False),
            ('date', 'in', list({line['date'] for line in new_values})),
        ], ['date', 'amount', 'payment_ref'], order='id')
        if not feed_lines:
            return new_values, Line
        used = set()
        kept = []
        unsure = 0
        for values in new_values:
            label = _normalize(values['payment_ref'])
            same = feed_lines.filtered(lambda line: line.id not in used and line.date == fields.Date.to_date(
                values['date']) and not currency.compare_amounts(line.amount, values['amount']))
            match = next((line for line in same if _labels_match(label, _normalize(line.payment_ref))), None)
            if match:
                used.add(match.id)
                continue
            # same day and amount, another label: maybe the same transaction, imported and left to check
            unsure += bool(same)
            kept.append(values)
        if unsure:
            self.env.user._bus_send('simple_notification', {'type': 'warning', 'message': self.env._(
                '%s transaction(s) have the same date and amount as a line of the bank feed, with another label: '
                'imported, check them for duplicates.', unsure)})
        return kept, Line.browse(list(used))

    def action_import(self):
        self.ensure_one()
        statements = self.env['account.bank.statement']
        skipped = 0
        for attachment in self.attachment_ids:
            filename = attachment.name or ''
            # the content of an attachment is a lazy binary value
            raw = attachment.raw
            data = bytes(getattr(raw, 'content', raw) or b'')
            for statement in self._parse_file(data, filename):
                created, left_out = self._import_statement(statement, filename, attachment)
                statements |= created
                skipped += left_out
        if not statements:
            raise UserError(_(
                'Every transaction of %(count)s file(s) was already imported.', count=len(self.attachment_ids),
            ) if skipped else _('No transaction was found in the file(s).'))

        action = self.env['ir.actions.act_window']._for_xml_id('account.action_bank_statement_tree')
        action['domain'] = [('id', 'in', statements.ids)]
        action['context'] = {'create': False}
        if skipped:
            message = _('%(imported)s transaction(s) imported, %(skipped)s already there.',
                        imported=len(statements.line_ids), skipped=skipped)
            self.env.user._bus_send('simple_notification', {
                'type': 'info', 'message': message,
            })
        return action
