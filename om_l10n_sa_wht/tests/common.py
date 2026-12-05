from odoo import Command


def sa_wht_books(env, company):
    """Payments of November 2026 of a Saudi company to non-residents: rent grossed up (the payer bears the tax),
    royalties withheld from the payment, technical services at a treaty rate, and a bill not paid yet."""
    env = env(context=dict(env.context, tracking_disable=True))
    sa = env.ref('base.sa')
    company.write({'vat': '310123456700003', 'country_id': sa.id, 'tax_exigibility': True})
    template = env['account.chart.template'].with_company(company)

    def tax(xmlid):
        record = template.ref(xmlid)
        record.active = True
        return record

    taxes = {
        'rent_gross': tax('sa_withholding_tax_5_rental'),
        'royalty': tax('sa_withholding_tax_15_royalties_d'),
        'technical': tax('sa_withholding_tax_5_international_telecommunication_d'),
        'management': tax('sa_withholding_tax_20_managerial_d'),
    }
    gb = env.ref('base.uk')
    env['om.l10n.sa.wht.treaty.rate'].create({'country_id': gb.id, 'category': '3', 'rate': 2.5,
                                              'note': 'Technical services'})
    Partner = env['res.partner']
    partners = {
        'landlord': Partner.create({'name': 'Dubai Properties FZE', 'country_id': env.ref('base.ae').id}),
        'licensor': Partner.create({'name': 'Munich Brands GmbH', 'country_id': env.ref('base.de').id,
                                    'additional_identifiers': {'SA_TIN': '3999999999'}}),
        'consultant': Partner.create({
            'name': 'London Engineering Ltd', 'country_id': gb.id, 'additional_identifiers': {'SA_TIN': '3888888888'},
            'om_sa_wht_certificate_number': 'TRC-2026-001', 'om_sa_wht_certificate_date_from': '2026-01-01',
            'om_sa_wht_certificate_date_to': '2026-12-31'}),
        'saudi': Partner.create({'name': 'Jeddah Advisory', 'country_id': sa.id, 'vat': '300000000300003'}),
    }
    bank = env['account.journal'].search([('company_id', '=', company.id), ('type', '=', 'bank')], limit=1)
    # payments with a journal entry: through the outstanding payments account
    outstanding = env['account.account'].search([('company_ids', 'in', company.id), ('code', '=', '150900')], limit=1)
    bank.outbound_payment_method_line_ids.payment_account_id = outstanding

    def bill(partner, date, lines, post=True):
        move = env['account.move'].with_company(company).create({
            'move_type': 'in_invoice', 'partner_id': partners[partner].id, 'invoice_date': date, 'date': date,
            'invoice_line_ids': [Command.create({'name': name, 'quantity': 1, 'price_unit': price,
                                                 'tax_ids': [Command.set(taxes[name].ids)]})
                                 for name, price in lines],
        })
        if post:
            move.action_post()
        return move

    def pay(move, date):
        wizard = env['account.payment.register'].with_context(
            active_model='account.move', active_ids=move.ids).create({'payment_date': date, 'journal_id': bank.id})
        return wizard._create_payments()

    bills = {
        'rent': bill('landlord', '2026-10-28', [('rent_gross', 10000.0)]),
        'royalty': bill('licensor', '2026-11-02', [('royalty', 20000.0)]),
        'technical': bill('consultant', '2026-11-03', [('technical', 4000.0)]),
        'saudi': bill('saudi', '2026-11-04', [('management', 1000.0)]),
        'unpaid': bill('landlord', '2026-11-20', [('rent_gross', 5000.0)]),
    }
    payments = {name: pay(bills[name], date) for name, date in (
        ('rent', '2026-11-05'), ('royalty', '2026-11-10'), ('technical', '2026-11-12'), ('saudi', '2026-11-14'))}
    return {'company': company, 'taxes': taxes, 'partners': partners, 'bills': bills, 'payments': payments,
            'bank': bank}
