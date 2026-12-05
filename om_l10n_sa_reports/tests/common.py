from odoo import Command, fields


def saudi_books(env, company):
    """Books of a Saudi company (chart 'sa', fiscal year January-December) for 2025 and 2026.

    2025: capital, a long-term loan, a sale and a purchase paid, salaries. 2026: equipment paid from a second bank
    account that goes into overdraft, its depreciation, a sale partly paid, a purchase unpaid, a customer who paid
    in advance (credit balance), a vendor paid in advance (debit balance), salaries, end of service charged, a
    remeasurement of the end of service in other comprehensive income (an account mapped by hand), loan interest,
    interest received, the zakat provision, a transfer to a statutory reserve (an account mapped by hand),
    dividends, and a sundry asset on an account of its own that is not mapped. Returns a dict of the records the
    tests look at.
    """
    env = env(context={**env.context, 'allowed_company_ids': [company.id]})
    company = company.with_env(env)
    chart = env['account.chart.template'].with_company(company)
    Account = env['account.account'].with_company(company)
    Move = env['account.move']

    def day(value):
        return fields.Date.to_date(value)

    def new_account(code, name, account_type):
        return Account.create({'code': code, 'name': name, 'account_type': account_type,
                               'tag_ids': [Command.clear()], 'company_ids': [Command.set(company.ids)]})

    misc = env['account.journal'].search([('company_id', '=', company.id), ('type', '=', 'general')], limit=1)
    bank_journal = env['account.journal'].search([('company_id', '=', company.id), ('type', '=', 'bank')], limit=1)
    bank = bank_journal.default_account_id
    second_bank = env['account.journal'].create({
        'name': 'Overdraft Bank', 'code': 'ODB', 'type': 'bank', 'company_id': company.id}).default_account_id
    receivable = chart.ref('sa_account_102011')
    payable = chart.ref('sa_account_201002')

    partners = env['res.partner'].create([{'name': name, 'company_id': company.id} for name in (
        'Riyadh Retail', 'Jeddah Wholesale', 'Dammam Advance', 'Najd Supplies', 'Furniture House',
        'Advance Vendor')])
    customer_a, customer_b, customer_c, vendor_x, vendor_z, vendor_w = partners

    def entry(date, ref, lines):
        move = Move.create({
            'move_type': 'entry', 'journal_id': misc.id, 'date': day(date), 'ref': ref,
            'line_ids': [Command.create({
                'account_id': account.id, 'debit': debit, 'credit': credit, 'name': ref,
                'partner_id': partner.id if partner else False,
            }) for account, debit, credit, partner in lines],
        })
        move.action_post()
        return move

    def invoice(move_type, partner, date, account, amount):
        move = Move.create({
            'move_type': move_type, 'partner_id': partner.id, 'invoice_date': day(date), 'date': day(date),
            'invoice_line_ids': [Command.create({
                'name': account.name, 'account_id': account.id, 'quantity': 1, 'price_unit': amount,
                'tax_ids': [Command.clear()]})],
        })
        move.action_post()
        return move

    def pay(document, date, amount, account):
        """A payment of ``amount`` from or to ``account``, matched with ``document``."""
        line = document.line_ids.filtered(lambda item: item.account_id.account_type in (
            'asset_receivable', 'liability_payable'))
        incoming = line.balance > 0
        payment = entry(date, 'Payment %s' % document.name, [
            (account, amount if incoming else 0.0, 0.0 if incoming else amount, None),
            (line.account_id, 0.0 if incoming else amount, amount if incoming else 0.0, document.partner_id)])
        (line | payment.line_ids.filtered(lambda item: item.account_id == line.account_id)).reconcile()
        return payment

    records = {'partners': partners, 'bank': bank, 'second_bank': second_bank}
    # 2025
    entry('2025-01-05', 'Capital', [(bank, 1000000.0, 0.0, None),
                                    (chart.ref('sa_account_601000'), 0.0, 1000000.0, None)])
    entry('2025-02-01', 'Long-term loan', [(bank, 400000.0, 0.0, None),
                                           (chart.ref('sa_account_200100'), 0.0, 400000.0, None)])
    sale = invoice('out_invoice', customer_a, '2025-03-10', chart.ref('sa_account_500001'), 500000.0)
    purchase = invoice('in_invoice', vendor_x, '2025-03-15', chart.ref('sa_account_400001'), 200000.0)
    pay(sale, '2025-04-01', 500000.0, bank)
    pay(purchase, '2025-04-05', 200000.0, bank)
    entry('2025-12-28', 'Salaries 2025', [(chart.ref('sa_account_400003'), 100000.0, 0.0, None),
                                          (bank, 0.0, 100000.0, None)])
    # 2026
    equipment = invoice('in_invoice', vendor_z, '2026-01-20', chart.ref('sa_account_100108'), 300000.0)
    pay(equipment, '2026-02-01', 300000.0, second_bank)
    records['sale_b'] = invoice('out_invoice', customer_b, '2026-05-10', chart.ref('sa_account_500001'), 800000.0)
    pay(records['sale_b'], '2026-06-10', 500000.0, bank)
    records['bill_x'] = invoice('in_invoice', vendor_x, '2026-06-15', chart.ref('sa_account_400001'), 250000.0)
    entry('2026-06-30', 'Dividends', [(chart.ref('sa_account_605000'), 50000.0, 0.0, None),
                                      (bank, 0.0, 50000.0, None)])
    entry('2026-11-01', 'Advance from customer', [(bank, 20000.0, 0.0, None), (receivable, 0.0, 20000.0, customer_c)])
    entry('2026-11-02', 'Advance to vendor', [(payable, 15000.0, 0.0, vendor_w), (bank, 0.0, 15000.0, None)])
    entry('2026-12-28', 'Salaries 2026', [(chart.ref('sa_account_400003'), 120000.0, 0.0, None),
                                          (bank, 0.0, 120000.0, None)])
    entry('2026-12-31', 'End of service', [(chart.ref('sa_account_400008'), 25000.0, 0.0, None),
                                           (chart.ref('sa_account_202001'), 0.0, 25000.0, None)])
    remeasurement = new_account('450100', 'Remeasurement of End of Service', 'expense')
    entry('2026-12-31', 'Remeasurement', [(remeasurement, 5000.0, 0.0, None),
                                          (chart.ref('sa_account_202001'), 0.0, 5000.0, None)])
    entry('2026-12-31', 'Loan interest', [(chart.ref('sa_account_400059'), 16000.0, 0.0, None),
                                          (bank, 0.0, 16000.0, None)])
    entry('2026-12-31', 'Interest received', [(bank, 4000.0, 0.0, None),
                                              (chart.ref('sa_account_500009'), 0.0, 4000.0, None)])
    entry('2026-12-31', 'Depreciation', [(chart.ref('sa_account_401006'), 30000.0, 0.0, None),
                                         (chart.ref('sa_account_110900'), 0.0, 30000.0, None)])
    entry('2026-12-31', 'Zakat provision', [(chart.ref('sa_account_400072'), 12000.0, 0.0, None),
                                            (chart.ref('sa_account_201019'), 0.0, 12000.0, None)])
    statutory = new_account('603000', 'Statutory Reserve', 'equity')
    entry('2026-12-31', 'Statutory reserve', [(chart.ref('sa_account_604000'), 10000.0, 0.0, None),
                                              (statutory, 0.0, 10000.0, None)])
    sundry = new_account('180100', 'Sundry Asset', 'asset_current')
    entry('2026-12-31', 'Sundry asset', [(sundry, 7000.0, 0.0, None), (bank, 0.0, 7000.0, None)])
    env['om.l10n.sa.account.map'].create([
        {'company_id': company.id, 'account_id': remeasurement.id, 'category': 'oci_items'},
        {'company_id': company.id, 'account_id': statutory.id, 'category': 'statutory_reserve'},
    ])
    records.update(remeasurement=remeasurement, statutory=statutory, sundry=sundry)
    return records
