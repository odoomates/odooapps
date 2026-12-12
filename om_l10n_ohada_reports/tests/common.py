from odoo import Command, fields


def ohada_books(env, company, year):
    """Two years of books of a company on a SYSCOHADA chart (Cameroon chart cm): ``year`` - 1 and ``year``.

    Capital and a bank loan, sales and purchases at 19.25 % VAT, a credit note, a machine bought, depreciated and
    sold (book value and proceeds in class 8), a vehicle bought and paid from a second bank account in overdraft,
    depreciation, payroll, closing inventory, interest, an investment grant, income tax, a customer who paid too
    much and an invoice due in the second year after the end of year. Returns a dict of the records the tests look at.
    """
    env = env(context={**env.context, 'allowed_company_ids': [company.id]})
    company = company.with_env(env)
    chart = env['account.chart.template'].with_company(company)
    Account = env['account.account'].with_company(company)

    def account(code):
        return Account.search([('code', '=like', '%s%%' % code), ('company_ids', 'in', company.id)],
                              order='code', limit=1)

    partners = env['res.partner'].create([{'name': name, 'company_id': company.id} for name in (
        'Boulangerie du Littoral', 'Hôtel de la Sanaga', 'Pharmacie Akwa', 'Grossiste Mboppi', 'Garage Bonabéri',
        'Machines du Wouri')])
    customer_a, customer_b, customer_c, supplier_x, supplier_y, supplier_z = partners
    misc = env['account.journal'].search([('company_id', '=', company.id), ('type', '=', 'general')], limit=1)
    bank = env['account.journal'].search([('company_id', '=', company.id), ('type', '=', 'bank')], limit=1)
    bank_account = bank.default_account_id
    overdraft_account = Account.create({'code': '521900', 'name': 'Banque B (découvert)',
                                        'account_type': 'asset_cash', 'company_ids': [Command.set(company.ids)]})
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

    def invoice(move_type, partner, date, lines, due=None):
        """An invoice, a bill or a credit note: lines (account code, price, tax xml id)."""
        values = {
            'move_type': move_type, 'partner_id': partner.id, 'invoice_date': date, 'date': date,
            'invoice_line_ids': [Command.create({
                'name': code, 'account_id': account(code).id, 'quantity': 1, 'price_unit': price,
                'tax_ids': [Command.set(chart.ref(tax).ids if tax else [])],
            }) for code, price, tax in lines],
        }
        if due:
            values['invoice_date_due'] = due
        move = env['account.move'].create(values)
        move.action_post()
        return move

    receivable = account('4111')
    payable = account('4011')
    records = {'partners': partners, 'bank_account': bank_account, 'overdraft_account': overdraft_account}

    # year N-1: capital, a loan, a machine, a sale and a purchase, both settled
    entry(day(1, 2, previous), 'Capital', [(bank_account, 10000000, 0, None), (account('1013'), 0, 10000000, None)])
    entry(day(2, 1, previous), 'Loan', [(bank_account, 5000000, 0, None), (account('162'), 0, 5000000, None)])
    entry(day(2, 10, previous), 'Machine', [(account('2411'), 2000000, 0, None), (bank_account, 0, 2000000, None)])
    invoice('out_invoice', customer_a, day(3, 15, previous), [('7011', 2000000, 'tva_sale_19_25')])
    invoice('in_invoice', supplier_x, day(4, 10, previous), [('6011', 1200000, 'tva_purchase_good_19_25')])
    entry(day(5, 2, previous), 'Customer payment',
          [(bank_account, 2385000, 0, None), (receivable, 0, 2385000, customer_a)])
    entry(day(5, 20, previous), 'Supplier payment',
          [(payable, 1431000, 0, supplier_x), (bank_account, 0, 1431000, None)])
    entry(day(12, 31, previous), 'Depreciation machine',
          [(account('6813'), 400000, 0, None), (account('2841'), 0, 400000, None)])

    # year N: sales of goods and services, a credit note, purchases
    records['sales'] = (
        invoice('out_invoice', customer_a, day(3, 10), [('7011', 3000000, 'tva_sale_19_25')])
        | invoice('out_invoice', customer_b, day(3, 12), [('7061', 1000000, 'tva_sale_19_25')])
        | invoice('out_invoice', customer_c, day(6, 1), [('7061', 500000, None)], due=day(6, 1, year + 2))
    )
    records['credit_note'] = invoice('out_refund', customer_a, day(3, 20), [('7011', 200000, 'tva_sale_19_25')])
    records['purchases'] = (
        invoice('in_invoice', supplier_x, day(3, 5), [('6011', 1500000, 'tva_purchase_good_19_25')])
        | invoice('in_invoice', supplier_y, day(3, 7), [('6222', 600000, None)])
    )
    # a vehicle, paid from the second bank account (overdraft), depreciated
    records['vehicle'] = invoice('in_invoice', supplier_z, day(4, 1), [('2451', 6000000, None)])
    entry(day(4, 5), 'Vehicle payment', [(payable, 6000000, 0, supplier_z), (overdraft_account, 0, 6000000, None)])
    entry(day(12, 31), 'Depreciation vehicle',
          [(account('6813'), 1200000, 0, None), (account('2845'), 0, 1200000, None)])
    # the machine is sold: book value and proceeds outside ordinary activities (class 8)
    records['disposal'] = entry(day(9, 30), 'Machine disposal', [
        (account('812'), 1600000, 0, None), (account('2841'), 400000, 0, None), (account('2411'), 0, 2000000, None)])
    entry(day(9, 30), 'Machine sale', [(account('4851'), 1800000, 0, None), (account('822'), 0, 1800000, None)])
    entry(day(10, 15), 'Machine sale paid', [(bank_account, 1800000, 0, None), (account('4851'), 0, 1800000, None)])
    # customer A pays 4,000,000 for 3,338,500: a credit balance; customer B pays its invoice
    entry(day(4, 5), 'Customer A payment',
          [(bank_account, 4000000, 0, None), (receivable, 0, 4000000, customer_a)])
    entry(day(4, 6), 'Customer B payment',
          [(bank_account, 1192500, 0, None), (receivable, 0, 1192500, customer_b)])
    entry(day(4, 8), 'Supplier X payment', [(payable, 1788750, 0, supplier_x), (bank_account, 0, 1788750, None)])
    # payroll, partly paid
    entry(day(4, 30), 'Payroll', [(account('6611'), 800000, 0, None), (account('422'), 0, 800000, None)])
    entry(day(5, 2), 'Salaries paid', [(account('422'), 700000, 0, None), (bank_account, 0, 700000, None)])
    # closing inventory of goods, interest, an investment grant, income tax
    entry(day(12, 31), 'Inventory', [(account('3111'), 300000, 0, None), (account('6031'), 0, 300000, None)])
    entry(day(6, 30), 'Loan interest', [(account('6712'), 150000, 0, None), (bank_account, 0, 150000, None)])
    entry(day(7, 1), 'Investment grant', [(bank_account, 500000, 0, None), (account('1411'), 0, 500000, None)])
    entry(day(12, 31), 'Income tax', [(account('891'), 250000, 0, None), (account('441'), 0, 250000, None)])
    return records
