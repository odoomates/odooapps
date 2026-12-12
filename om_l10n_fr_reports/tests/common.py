from odoo import Command, fields


def french_books(env, company, year):
    """Two years of books of a French company (chart fr_comp): ``year`` - 1 and ``year``.

    Sales and purchases at 20, 10 and 5.5 % VAT, a machine bought with its VAT on fixed assets and depreciated, a
    bank account in overdraft, a customer who paid too much (credit balance), a supplier paid in advance (debit
    balance), payroll, interest, exceptional items, employee profit-sharing and income tax. Returns a dict of
    the records the tests look at.
    """
    env = env(context={**env.context, 'allowed_company_ids': [company.id]})
    company = company.with_env(env)
    chart = env['account.chart.template'].with_company(company)

    def account(code):
        return env['account.account'].with_company(company).search(
            [('code', '=', code), ('company_ids', 'in', company.id)], limit=1)

    def tax(xmlid):
        return chart.ref(xmlid)

    partners = env['res.partner'].create([{'name': name, 'company_id': company.id} for name in (
        'Boulangerie Martin', 'Librairie Dupont', 'Pharmacie Leroy', 'Grossiste Durand', 'Imprimerie Petit',
        'Machines Bernard')])
    customer_a, customer_b, customer_c, supplier_x, supplier_y, supplier_z = partners
    misc = env['account.journal'].search([('company_id', '=', company.id), ('type', '=', 'general')], limit=1)
    bank = env['account.journal'].search([('company_id', '=', company.id), ('type', '=', 'bank')], limit=1)
    bank_account = bank.default_account_id
    overdraft_account = account('512100')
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
        """An invoice or a bill: lines (account code, price, tax xml id)."""
        move = env['account.move'].create({
            'move_type': move_type, 'partner_id': partner.id, 'invoice_date': date, 'date': date,
            'invoice_line_ids': [Command.create({
                'name': code, 'account_id': account(code).id, 'quantity': 1, 'price_unit': price,
                'tax_ids': [Command.set(tax(tax_xmlid).ids)],
            }) for code, price, tax_xmlid in lines],
        })
        move.action_post()
        return move

    receivable = account('411100')
    payable = account('401100')
    records = {'partners': partners, 'bank_account': bank_account, 'overdraft_account': overdraft_account}

    # year N-1: capital, a loan, a sale and a purchase, both settled
    entry(day(1, 2, previous), 'Capital', [(bank_account, 50000, 0, None), (account('101300'), 0, 50000, None)])
    entry(day(2, 1, previous), 'Loan', [(bank_account, 30000, 0, None), (account('164000'), 0, 30000, None)])
    invoice('out_invoice', customer_a, day(3, 15, previous), [('707000', 10000, 'tva_normale')])
    invoice('in_invoice', supplier_x, day(4, 10, previous), [('607000', 4000, 'tva_acq_normale')])
    entry(day(5, 2, previous), 'Customer payment',
          [(bank_account, 12000, 0, None), (receivable, 0, 12000, customer_a)])
    entry(day(5, 20, previous), 'Supplier payment',
          [(payable, 4800, 0, supplier_x), (bank_account, 0, 4800, None)])

    # year N: sales and purchases at 20, 10 and 5.5 %
    records['sales'] = (
        invoice('out_invoice', customer_a, day(3, 10), [('707000', 12000, 'tva_normale')])
        | invoice('out_invoice', customer_b, day(3, 12), [('706000', 3000, 'tva_intermediaire')])
        | invoice('out_invoice', customer_c, day(3, 20), [('707000', 2000, 'tva_reduite')])
    )
    records['purchases'] = (
        invoice('in_invoice', supplier_x, day(3, 5), [('607000', 5000, 'tva_acq_normale')])
        | invoice('in_invoice', supplier_x, day(3, 6), [('606100', 1000, 'tva_acq_intermediaire')])
        | invoice('in_invoice', supplier_y, day(3, 7), [('607000', 800, 'tva_acq_reduite')])
    )
    # a machine, its VAT on fixed assets, paid from the second bank account (overdraft)
    records['machine'] = invoice('in_invoice', supplier_z, day(3, 1), [('215400', 12000, 'tva_imm_normale')])
    entry(day(3, 25), 'Machine payment', [(payable, 14400, 0, supplier_z), (overdraft_account, 0, 14400, None)])
    entry(day(12, 31), 'Depreciation', [(account('681120'), 2000, 0, None), (account('281500'), 0, 2000, None)])
    # customer B pays 4,000 for 3,300: a credit balance; supplier Y paid 1,000 for 844: a debit balance
    entry(day(4, 5), 'Customer B payment', [(bank_account, 4000, 0, None), (receivable, 0, 4000, customer_b)])
    entry(day(4, 6), 'Customer A payment', [(bank_account, 10000, 0, None), (receivable, 0, 10000, customer_a)])
    entry(day(4, 8), 'Supplier Y payment', [(payable, 1000, 0, supplier_y), (bank_account, 0, 1000, None)])
    # payroll
    entry(day(4, 30), 'Payroll', [
        (account('641100'), 8000, 0, None), (account('645100'), 3000, 0, None),
        (account('421000'), 0, 6200, None), (account('431000'), 0, 4800, None)])
    entry(day(5, 2), 'Salaries paid', [(account('421000'), 6200, 0, None), (bank_account, 0, 6200, None)])
    # rent paid for a year, a third of it for next year (prepaid)
    entry(day(6, 1), 'Rent', [(account('613200'), 1500, 0, None), (bank_account, 0, 1500, None)])
    entry(day(12, 31), 'Prepaid rent', [(account('486000'), 500, 0, None), (account('613200'), 0, 500, None)])
    # financial and exceptional items
    entry(day(6, 30), 'Loan interest', [(account('661160'), 600, 0, None), (bank_account, 0, 600, None)])
    entry(day(7, 15), 'Investment income', [(bank_account, 150, 0, None), (account('764000'), 0, 150, None)])
    entry(day(9, 1), 'Penalty', [(account('678000'), 300, 0, None), (bank_account, 0, 300, None)])
    entry(day(9, 2), 'Insurance compensation', [(bank_account, 1000, 0, None), (account('778000'), 0, 1000, None)])
    # employee profit-sharing and income tax
    entry(day(12, 31), 'Profit-sharing', [(account('691000'), 200, 0, None), (account('424600'), 0, 200, None)])
    entry(day(12, 31), 'Income tax', [(account('695100'), 1200, 0, None), (account('444000'), 0, 1200, None)])
    return records
