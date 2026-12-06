from odoo import Command, fields

# the accounts the books use, by chart
CODES = {
    'de_skr03': {
        'capital': '0880', 'machine': '0210', 'machine_depreciation': '0219', 'provisions': '0970',
        'revenue': '8400', 'materials': '3400', 'salaries': '4120', 'social': '4130', 'depreciation': '4830',
        'rent': '4210', 'advertising': '4600', 'interest_expense': '2100', 'interest_income': '2650',
        'income_tax': '2200', 'vehicle_tax': '4510',
        'sale_tax': 'tax_ust_19_skr03', 'purchase_tax': 'tax_vst_19_skr03',
    },
    'de_skr04': {
        'capital': '2900', 'machine': '0440', 'machine_depreciation': '0449', 'provisions': '3070',
        'revenue': '4400', 'materials': '5400', 'salaries': '6020', 'social': '6110', 'depreciation': '6220',
        'rent': '6310', 'advertising': '6600', 'interest_expense': '7300', 'interest_income': '7100',
        'income_tax': '7600', 'vehicle_tax': '7685',
        'sale_tax': 'tax_ust_19_skr04', 'purchase_tax': 'tax_vst_19_skr04',
    },
}


def german_books(env, company, year):
    """Two years of books of a German company (SKR03 or SKR04): ``year`` - 1 and ``year``.

    Capital, sales and purchases at 19 %, a machine depreciated through its contra account (an account without
    an HGB tag), a customer who paid too much (credit balance), a supplier paid in advance (debit balance), a
    second bank account in overdraft, payroll, rent, advertising, provisions, interest, income and other taxes.
    Returns a dict of the records the tests look at.
    """
    env = env(context={**env.context, 'allowed_company_ids': [company.id]})
    company = company.with_env(env)
    codes = CODES[company.chart_template]
    chart = env['account.chart.template'].with_company(company)

    def account(key):
        return env['account.account'].with_company(company).search(
            [('code', '=', codes.get(key, key)), ('company_ids', 'in', company.id)], limit=1)

    partners = env['res.partner'].create([{'name': name, 'company_id': company.id} for name in (
        'Bäckerei Huber', 'Buchhandlung Krause', 'Apotheke Wolf', 'Großhandel Schmid', 'Druckerei Becker',
        'Maschinenbau Richter')])
    customer_a, customer_b, _customer_c, supplier_x, supplier_y, supplier_z = partners
    misc = env['account.journal'].search([('company_id', '=', company.id), ('type', '=', 'general')], limit=1)
    bank_journals = env['account.journal'].search([('company_id', '=', company.id), ('type', '=', 'bank')])
    bank_account = bank_journals[0].default_account_id
    overdraft_account = env['account.journal'].create({
        'name': 'Volksbank', 'type': 'bank', 'code': 'VB', 'company_id': company.id}).default_account_id
    receivable = company.partner_id.with_company(company).property_account_receivable_id
    payable = company.partner_id.with_company(company).property_account_payable_id
    previous = year - 1

    def day(month, dom, which=None):
        return fields.Date.to_date('%s-%02d-%02d' % (which or year, month, dom))

    def entry(date, ref, lines):
        """An entry of the miscellaneous journal: lines (account, debit, credit, partner)."""
        move = env['account.move'].create({
            'move_type': 'entry', 'journal_id': misc.id, 'date': date, 'ref': ref,
            'line_ids': [Command.create({
                'account_id': line_account.id, 'debit': debit, 'credit': credit, 'name': ref,
                'partner_id': partner.id if partner else False,
            }) for line_account, debit, credit, partner in lines],
        })
        move.action_post()
        return move

    def invoice(move_type, partner, date, lines):
        """An invoice or a bill: lines (account key, price, tax key)."""
        move = env['account.move'].create({
            'move_type': move_type, 'partner_id': partner.id, 'invoice_date': date, 'date': date,
            'invoice_line_ids': [Command.create({
                'name': key, 'account_id': account(key).id, 'quantity': 1, 'price_unit': price,
                'tax_ids': [Command.set(chart.ref(codes[tax_key]).ids)],
            }) for key, price, tax_key in lines],
        })
        move.action_post()
        return move

    records = {'partners': partners, 'bank_account': bank_account, 'overdraft_account': overdraft_account,
               'receivable': receivable, 'payable': payable, 'account': account}

    # year N-1: capital, a sale and a purchase, both settled
    entry(day(1, 2, previous), 'Capital', [(bank_account, 25000, 0, None), (account('capital'), 0, 25000, None)])
    invoice('out_invoice', customer_a, day(3, 15, previous), [('revenue', 10000, 'sale_tax')])
    invoice('in_invoice', supplier_x, day(4, 10, previous), [('materials', 4000, 'purchase_tax')])
    entry(day(5, 2, previous), 'Customer payment',
          [(bank_account, 11900, 0, None), (receivable, 0, 11900, customer_a)])
    entry(day(5, 20, previous), 'Supplier payment',
          [(payable, 4760, 0, supplier_x), (bank_account, 0, 4760, None)])

    # year N: sales and purchases at 19 %
    records['sales'] = (
        invoice('out_invoice', customer_a, day(3, 10), [('revenue', 20000, 'sale_tax')])
        | invoice('out_invoice', customer_b, day(3, 12), [('revenue', 3000, 'sale_tax')])
    )
    records['purchases'] = (
        invoice('in_invoice', supplier_x, day(3, 5), [('materials', 6000, 'purchase_tax')])
        | invoice('in_invoice', supplier_y, day(3, 7), [('materials', 800, 'purchase_tax')])
    )
    # a machine paid from the second bank account (overdraft), depreciated through its contra account
    records['machine'] = invoice('in_invoice', supplier_z, day(3, 1), [('machine', 10000, 'purchase_tax')])
    entry(day(3, 25), 'Machine payment', [(payable, 11900, 0, supplier_z), (overdraft_account, 0, 11900, None)])
    entry(day(12, 31), 'Depreciation', [(account('depreciation'), 2000, 0, None),
                                        (account('machine_depreciation'), 0, 2000, None)])
    # customer B pays 4,000 for 3,570: a credit balance; supplier Y paid 1,000 for 952: a debit balance
    entry(day(4, 5), 'Customer B payment', [(bank_account, 4000, 0, None), (receivable, 0, 4000, customer_b)])
    entry(day(4, 6), 'Customer A payment', [(bank_account, 15000, 0, None), (receivable, 0, 15000, customer_a)])
    entry(day(4, 8), 'Supplier Y payment', [(payable, 1000, 0, supplier_y), (bank_account, 0, 1000, None)])
    # payroll, rent, advertising
    entry(day(4, 30), 'Payroll', [(account('salaries'), 5000, 0, None), (account('social'), 1000, 0, None),
                                  (bank_account, 0, 6000, None)])
    entry(day(6, 1), 'Rent', [(account('rent'), 1200, 0, None), (bank_account, 0, 1200, None)])
    entry(day(6, 2), 'Advertising', [(account('advertising'), 700, 0, None), (bank_account, 0, 700, None)])
    # financial items, provisions and taxes
    entry(day(6, 30), 'Interest', [(account('interest_expense'), 300, 0, None), (bank_account, 0, 300, None)])
    entry(day(7, 15), 'Interest income', [(bank_account, 50, 0, None), (account('interest_income'), 0, 50, None)])
    entry(day(12, 31), 'Provision', [(account('rent'), 400, 0, None), (account('provisions'), 0, 400, None)])
    entry(day(12, 31), 'Vehicle tax', [(account('vehicle_tax'), 200, 0, None), (bank_account, 0, 200, None)])
    entry(day(12, 31), 'Income tax', [(account('income_tax'), 900, 0, None), (bank_account, 0, 900, None)])
    return records
