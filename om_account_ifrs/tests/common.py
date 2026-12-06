from odoo import Command, fields


def ifrs_books(env, company):
    """Books of a company on any chart of accounts for 2025 and 2026, on accounts of its own: capital, a bank loan
    mapped by code prefix, a sale and a purchase of 2025 paid, a sale of 2026 still open, a customer who paid in
    advance (credit balance), equipment, its depreciation on an accumulated depreciation account, salaries mapped
    by hand (selling function), interest mapped to the finance costs, an office expense left unmapped, a
    revaluation through other comprehensive income, dividends and the income tax of the year on a payable mapped
    by hand. Returns a dict of the records the tests look at."""
    env = env(context={**env.context, 'allowed_company_ids': [company.id]})
    company = company.with_env(env)
    Account = env['account.account'].with_company(company)
    Move = env['account.move']
    Map = env['om.ifrs.account.map']

    def day(value):
        return fields.Date.to_date(value)

    def account(code, name, account_type, **extra):
        return Account.create({'code': code, 'name': name, 'account_type': account_type,
                               'company_ids': [Command.set(company.ids)], 'tag_ids': [Command.clear()], **extra})

    misc = env['account.journal'].search([('company_id', '=', company.id), ('type', '=', 'general')], limit=1)
    bank = env['account.journal'].search([('company_id', '=', company.id), ('type', '=', 'bank')],
                                         limit=1).default_account_id
    receivable = account('911100', 'Customers', 'asset_receivable', reconcile=True)
    payable = account('921100', 'Vendors', 'liability_payable', reconcile=True)
    capital = account('931000', 'Paid-up Capital', 'equity')
    dividends = account('931500', 'Dividends Declared', 'equity')
    loan = account('925010', 'Term Loan', 'liability_non_current')
    tax_payable = account('922900', 'Income Tax Payable', 'liability_current')
    equipment = account('912100', 'Equipment', 'asset_fixed')
    accumulated = account('912900', 'Accumulated Depreciation', 'asset_fixed')
    revenue = account('941000', 'Sales', 'income')
    cogs = account('951000', 'Cost of Goods Sold', 'expense_direct_cost')
    salaries = account('952000', 'Salaries', 'expense')
    depreciation = account('953000', 'Depreciation', 'expense_depreciation')
    interest = account('954000', 'Loan Interest', 'expense')
    office = account('955000', 'Office Expenses', 'expense')
    income_tax = account('956000', 'Income Tax', 'expense')
    revaluation = account('949000', 'Revaluation Surplus', 'income_other')
    Map.create([
        {'company_id': company.id, 'account_id': capital.id, 'category': 'share_capital'},
        {'company_id': company.id, 'account_id': dividends.id, 'category': 'dividends'},
        {'company_id': company.id, 'code_prefix': '9250', 'category': 'nc_borrowings'},
        {'company_id': company.id, 'account_id': tax_payable.id, 'category': 'current_tax_liab'},
        {'company_id': company.id, 'account_id': salaries.id, 'category': 'employee', 'function': 'distribution'},
        {'company_id': company.id, 'account_id': interest.id, 'category': 'finance_costs'},
        {'company_id': company.id, 'account_id': income_tax.id, 'category': 'income_tax'},
        {'company_id': company.id, 'account_id': revaluation.id, 'category': 'oci_items'},
    ])

    partners = env['res.partner'].create([{'name': name, 'company_id': company.id} for name in (
        'Customer A', 'Customer B', 'Vendor X', 'Vendor Y')])
    customer_a, customer_b, vendor_x, vendor_y = partners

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

    # 2025
    entry('2025-01-10', 'Capital', [(bank, 100000.0, 0.0, None), (capital, 0.0, 100000.0, None)])
    entry('2025-02-01', 'Loan', [(bank, 50000.0, 0.0, None), (loan, 0.0, 50000.0, None)])
    entry('2025-03-01', 'Sale', [(receivable, 40000.0, 0.0, customer_a), (revenue, 0.0, 40000.0, None)])
    entry('2025-03-05', 'Purchase', [(cogs, 15000.0, 0.0, None), (payable, 0.0, 15000.0, vendor_x)])
    entry('2025-04-01', 'Receipt', [(bank, 40000.0, 0.0, None), (receivable, 0.0, 40000.0, customer_a)])
    entry('2025-04-05', 'Payment', [(payable, 15000.0, 0.0, vendor_x), (bank, 0.0, 15000.0, None)])
    # 2026
    sale = entry('2026-02-01', 'Sale', [(receivable, 60000.0, 0.0, customer_a), (revenue, 0.0, 60000.0, None)])
    entry('2026-03-01', 'Equipment', [(equipment, 30000.0, 0.0, None), (payable, 0.0, 30000.0, vendor_y)])
    entry('2026-03-10', 'Equipment paid', [(payable, 30000.0, 0.0, vendor_y), (bank, 0.0, 30000.0, None)])
    entry('2026-04-30', 'Salaries', [(salaries, 12000.0, 0.0, None), (bank, 0.0, 12000.0, None)])
    entry('2026-05-15', 'Advance', [(bank, 5000.0, 0.0, None), (receivable, 0.0, 5000.0, customer_b)])
    entry('2026-06-30', 'Interest', [(interest, 2000.0, 0.0, None), (bank, 0.0, 2000.0, None)])
    entry('2026-07-31', 'Office', [(office, 1000.0, 0.0, None), (bank, 0.0, 1000.0, None)])
    entry('2026-11-30', 'Dividends', [(dividends, 8000.0, 0.0, None), (bank, 0.0, 8000.0, None)])
    entry('2026-12-31', 'Depreciation', [(depreciation, 6000.0, 0.0, None), (accumulated, 0.0, 6000.0, None)])
    entry('2026-12-31', 'Revaluation', [(equipment, 10000.0, 0.0, None), (revaluation, 0.0, 10000.0, None)])
    entry('2026-12-31', 'Income tax', [(income_tax, 3000.0, 0.0, None), (tax_payable, 0.0, 3000.0, None)])
    return {
        'bank': bank, 'receivable': receivable, 'capital': capital, 'loan': loan, 'salaries': salaries,
        'office': office, 'equipment': equipment, 'revaluation': revaluation, 'sale': sale, 'partners': partners,
    }
