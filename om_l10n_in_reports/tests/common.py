from odoo import Command, fields


def indian_books(env, company):
    """Books of an Indian company (chart 'in', financial year April-March) for the years 2024-25 and 2025-26.

    A customer invoice of 2022-23 still unpaid, capital and a secured loan, sales and purchases partly paid, a
    customer who paid in advance (credit balance), a vendor paid in advance (debit balance), a second bank account
    in overdraft, equipment and its depreciation on an account of its own that is not mapped, salaries, interest
    paid on an account mapped by hand to finance costs, interest received, closing stock and current tax mapped by
    hand. A vendor is a micro enterprise, a bill and an invoice are disputed. Returns a dict of the records the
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
                               'company_ids': [Command.set(company.ids)]})

    misc = env['account.journal'].search([('company_id', '=', company.id), ('type', '=', 'general')], limit=1)
    bank_journal = env['account.journal'].search([('company_id', '=', company.id), ('type', '=', 'bank')], limit=1)
    bank = bank_journal.default_account_id
    second_bank = env['account.journal'].create({
        'name': 'Overdraft Bank', 'code': 'ODB', 'type': 'bank', 'company_id': company.id}).default_account_id
    receivable = chart.ref('p10040')
    payable = chart.ref('p11211')

    partners = env['res.partner'].create([{'name': name, 'company_id': company.id} for name in (
        'Kerala Spices', 'Malabar Traders', 'Cochin Exports', 'Old Customer', 'Micro Supplies', 'Office Owner',
        'Machine House', 'Advance Vendor')])
    customer_a, customer_b, customer_c, customer_d, vendor_x, vendor_y, vendor_z, vendor_w = partners
    vendor_x.l10n_in_pan_entity_id = env['l10n_in.pan.entity'].create({
        'name': 'AAACX4321M', 'msme_type': 'micro'})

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

    def invoice(move_type, partner, date, account, amount, due=None, **values):
        move = Move.create({
            'move_type': move_type, 'partner_id': partner.id, 'invoice_date': day(date), 'date': day(date),
            'invoice_date_due': day(due or date),
            'invoice_line_ids': [Command.create({
                'name': account.name, 'account_id': account.id, 'quantity': 1, 'price_unit': amount,
                'tax_ids': [Command.clear()]})],
            **values,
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

    # 2022-23: an invoice never paid
    records['old_invoice'] = invoice('out_invoice', customer_d, '2023-01-15', chart.ref('p20011'), 40000.0)
    # 2024-25
    entry('2024-04-02', 'Capital', [(bank, 1000000.0, 0.0, None), (chart.ref('p1111'), 0.0, 1000000.0, None)])
    entry('2024-05-01', 'Secured loan', [(bank, 500000.0, 0.0, None), (chart.ref('p11222'), 0.0, 500000.0, None)])
    sale = invoice('out_invoice', customer_a, '2024-06-10', chart.ref('p20011'), 200000.0)
    purchase = invoice('in_invoice', vendor_x, '2024-07-01', chart.ref('p2122'), 80000.0)
    pay(sale, '2024-08-01', 200000.0, bank)
    pay(purchase, '2024-08-05', 80000.0, bank)
    # 2025-26: equipment paid from the second bank account, which goes into overdraft
    equipment = invoice('in_invoice', vendor_z, '2025-04-15', chart.ref('p1013'), 300000.0)
    pay(equipment, '2025-12-15', 300000.0, second_bank)
    records['sale_a'] = invoice('out_invoice', customer_a, '2025-05-10', chart.ref('p20011'), 500000.0,
                                due='2025-06-09')
    records['sale_b'] = invoice('out_invoice', customer_b, '2025-06-01', chart.ref('p20021'), 150000.0,
                                followup_disputed=True, om_in_credit_quality='impaired')
    records['sale_not_due'] = invoice('out_invoice', customer_a, '2026-03-20', chart.ref('p20011'), 60000.0,
                                      due='2026-04-19')
    records['bill_x'] = invoice('in_invoice', vendor_x, '2025-07-01', chart.ref('p2122'), 200000.0)
    records['bill_y'] = invoice('in_invoice', vendor_y, '2025-08-01', chart.ref('p2102'), 50000.0,
                                followup_disputed=True)
    pay(records['sale_a'], '2025-09-01', 300000.0, bank)
    pay(records['bill_x'], '2025-10-01', 120000.0, bank)
    entry('2025-11-01', 'Advance from customer', [(bank, 25000.0, 0.0, None), (receivable, 0.0, 25000.0, customer_c)])
    entry('2025-11-02', 'Advance to vendor', [(payable, 10000.0, 0.0, vendor_w), (bank, 0.0, 10000.0, None)])
    entry('2025-12-31', 'Salaries', [(chart.ref('p2101'), 60000.0, 0.0, None), (bank, 0.0, 60000.0, None)])
    interest = new_account('610100', 'Interest on Loans', 'expense')
    entry('2026-01-31', 'Loan interest', [(interest, 30000.0, 0.0, None), (bank, 0.0, 30000.0, None)])
    entry('2026-02-28', 'Interest received', [(bank, 5000.0, 0.0, None), (chart.ref('p2010'), 0.0, 5000.0, None)])
    accumulated = new_account('101399', 'Accumulated Depreciation - Equipment', 'asset_fixed')
    entry('2026-03-31', 'Depreciation', [(chart.ref('p213300'), 30000.0, 0.0, None), (accumulated, 0.0, 30000.0, None)])
    entry('2026-03-31', 'Closing stock', [(chart.ref('p10031'), 50000.0, 0.0, None),
                                          (chart.ref('p2123'), 0.0, 50000.0, None)])
    current_tax = new_account('620100', 'Current Tax', 'expense')
    tax_provision = new_account('113100', 'Provision for Income Tax', 'liability_current')
    entry('2026-03-31', 'Income tax', [(current_tax, 40000.0, 0.0, None), (tax_provision, 0.0, 40000.0, None)])
    env['om.l10n.in.account.map'].create([
        {'company_id': company.id, 'account_id': interest.id, 'category': 'finance'},
        {'company_id': company.id, 'account_id': current_tax.id, 'category': 'current_tax'},
        {'company_id': company.id, 'account_id': tax_provision.id, 'category': 'current_tax_liab'},
    ])
    records.update(interest=interest, accumulated=accumulated, current_tax=current_tax, tax_provision=tax_provision)
    return records
