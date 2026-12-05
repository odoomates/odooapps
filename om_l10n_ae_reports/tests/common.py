from odoo import Command, fields


def uae_books(env, company):
    """Books of a UAE company (chart 'ae', financial year January-December) for 2025 and 2026.

    Capital and a long-term bank loan, sales and purchases partly paid, an invoice of 2025 still open, a customer
    who paid in advance (credit balance), a vendor paid in advance (debit balance), equipment paid from a second
    bank account that goes into overdraft, salaries and the end of service provision, loan interest, interest
    received, depreciation on an accumulated depreciation account of its own that is not mapped, advertising, a
    doubtful debt, a revaluation of land through other comprehensive income, dividends, a transfer to the
    statutory reserve and the corporate tax of the year on a payable account mapped by hand. Returns a dict of the
    records the tests look at.
    """
    env = env(context={**env.context, 'allowed_company_ids': [company.id]})
    company = company.with_env(env)
    chart = env['account.chart.template'].with_company(company)
    Account = env['account.account'].with_company(company)
    Move = env['account.move']

    def day(value):
        return fields.Date.to_date(value)

    def account(code):
        return chart.ref('uae_account_%s' % code)

    def new_account(code, name, account_type):
        return Account.create({'code': code, 'name': name, 'account_type': account_type,
                               'company_ids': [Command.set(company.ids)], 'tag_ids': [Command.clear()]})

    misc = env['account.journal'].search([('company_id', '=', company.id), ('type', '=', 'general')], limit=1)
    bank_journal = env['account.journal'].search([('company_id', '=', company.id), ('type', '=', 'bank')], limit=1)
    bank = bank_journal.default_account_id
    second_bank = env['account.journal'].create({
        'name': 'Overdraft Bank', 'code': 'ODB', 'type': 'bank', 'company_id': company.id}).default_account_id
    receivable = account('150100')
    payable = account('230100')

    partners = env['res.partner'].create([{'name': name, 'company_id': company.id} for name in (
        'Dubai Traders', 'Sharjah Services', 'Ajman Advance', 'Old Customer', 'Gulf Supplies', 'Office Landlord',
        'Furniture House', 'Advance Vendor')])
    customer_a, customer_b, customer_c, customer_d, vendor_x, vendor_y, vendor_z, vendor_w = partners

    def entry(date, ref, lines):
        move = Move.create({
            'move_type': 'entry', 'journal_id': misc.id, 'date': day(date), 'ref': ref,
            'line_ids': [Command.create({
                'account_id': line_account.id, 'debit': debit, 'credit': credit, 'name': ref,
                'partner_id': partner.id if partner else False,
            }) for line_account, debit, credit, partner in lines],
        })
        move.action_post()
        return move

    def invoice(move_type, partner, date, line_account, amount):
        move = Move.create({
            'move_type': move_type, 'partner_id': partner.id, 'invoice_date': day(date), 'date': day(date),
            'invoice_line_ids': [Command.create({
                'name': line_account.name, 'account_id': line_account.id, 'quantity': 1, 'price_unit': amount,
                'tax_ids': [Command.clear()]})],
        })
        move.action_post()
        return move

    def pay(document, date, amount, money):
        """A payment of ``amount`` from or to ``money``, matched with ``document``."""
        line = document.line_ids.filtered(lambda item: item.account_id.account_type in (
            'asset_receivable', 'liability_payable'))
        incoming = line.balance > 0
        payment = entry(date, 'Payment %s' % document.name, [
            (money, amount if incoming else 0.0, 0.0 if incoming else amount, None),
            (line.account_id, 0.0 if incoming else amount, amount if incoming else 0.0, document.partner_id)])
        (line | payment.line_ids.filtered(lambda item: item.account_id == line.account_id)).reconcile()
        return payment

    records = {'partners': partners, 'bank': bank, 'second_bank': second_bank}

    # 2025
    entry('2025-01-05', 'Capital', [(bank, 500000.0, 0.0, None), (account('601000'), 0.0, 500000.0, None)])
    entry('2025-02-01', 'Bank loan', [(bank, 300000.0, 0.0, None), (account('200100'), 0.0, 300000.0, None)])
    sale = invoice('out_invoice', customer_a, '2025-03-10', account('500100'), 200000.0)
    purchase = invoice('in_invoice', vendor_x, '2025-03-15', account('400100'), 80000.0)
    pay(sale, '2025-04-10', 200000.0, bank)
    pay(purchase, '2025-04-15', 80000.0, bank)
    records['old_invoice'] = invoice('out_invoice', customer_d, '2025-11-15', account('500100'), 30000.0)
    # 2026: equipment paid from the second bank account, which goes into overdraft
    equipment = invoice('in_invoice', vendor_z, '2026-02-01', account('110800'), 120000.0)
    pay(equipment, '2026-06-15', 120000.0, second_bank)
    records['sale_a'] = invoice('out_invoice', customer_a, '2026-03-10', account('500100'), 400000.0)
    records['sale_b'] = invoice('out_invoice', customer_b, '2026-04-01', account('500700'), 100000.0)
    records['bill_x'] = invoice('in_invoice', vendor_x, '2026-04-05', account('400100'), 150000.0)
    records['bill_y'] = invoice('in_invoice', vendor_y, '2026-05-01', account('420100'), 36000.0)
    pay(records['sale_a'], '2026-05-01', 250000.0, bank)
    pay(records['bill_x'], '2026-06-01', 100000.0, bank)
    entry('2026-07-01', 'Advance from customer', [(bank, 20000.0, 0.0, None), (receivable, 0.0, 20000.0, customer_c)])
    entry('2026-07-02', 'Advance to vendor', [(payable, 8000.0, 0.0, vendor_w), (bank, 0.0, 8000.0, None)])
    entry('2026-07-31', 'Salaries', [(account('410100'), 50000.0, 0.0, None), (bank, 0.0, 50000.0, None)])
    entry('2026-08-31', 'Loan interest', [(account('430300'), 15000.0, 0.0, None), (bank, 0.0, 15000.0, None)])
    entry('2026-09-30', 'Interest received', [(bank, 4000.0, 0.0, None), (account('520200'), 0.0, 4000.0, None)])
    entry('2026-10-01', 'Advertising', [(account('423800'), 6000.0, 0.0, None), (bank, 0.0, 6000.0, None)])
    entry('2026-11-30', 'Dividends', [(account('605000'), 40000.0, 0.0, None), (bank, 0.0, 40000.0, None)])
    entry('2026-12-31', 'End of service', [(account('411900'), 12000.0, 0.0, None),
                                           (account('220102'), 0.0, 12000.0, None)])
    accumulated = new_account('119900', 'Accumulated Depreciation - Equipment', 'asset_fixed')
    entry('2026-12-31', 'Depreciation', [(account('424100'), 24000.0, 0.0, None), (accumulated, 0.0, 24000.0, None)])
    entry('2026-12-31', 'Doubtful debt', [(account('440300'), 3000.0, 0.0, None), (receivable, 0.0, 3000.0, customer_b)])
    revaluation = new_account('530100', 'Revaluation Surplus (OCI)', 'income_other')
    entry('2026-12-31', 'Land revaluation', [(account('110100'), 50000.0, 0.0, None),
                                             (revaluation, 0.0, 50000.0, None)])
    entry('2026-12-31', 'Statutory reserve', [(account('604000'), 10000.0, 0.0, None),
                                              (account('603000'), 0.0, 10000.0, None)])
    tax_payable = new_account('210900', 'Corporate Tax Payable', 'liability_current')
    entry('2026-12-31', 'Corporate tax', [(account('440900'), 9000.0, 0.0, None), (tax_payable, 0.0, 9000.0, None)])
    env['om.l10n.ae.account.map'].create([
        {'company_id': company.id, 'account_id': revaluation.id, 'category': 'oci_items'},
        {'company_id': company.id, 'account_id': tax_payable.id, 'category': 'current_tax_liab'},
    ])
    records.update(accumulated=accumulated, revaluation=revaluation, tax_payable=tax_payable)
    return records
