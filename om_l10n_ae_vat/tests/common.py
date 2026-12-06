from odoo import Command


def ae_books(env, company, year=2026, month=11):
    """Sales and purchases of one month for a Dubai company: standard rated sales in two emirates, a credit note,
    an export, an exempt supply, a UAE purchase, a reverse charge service from abroad and a postponed import.
    Returns the records by name."""
    ref = env['account.chart.template'].with_company(company).ref
    uae = env.ref('base.ae')
    company.write({'state_id': env.ref('base.state_ae_du').id, 'country_id': uae.id, 'vat': '100123456700003',
                   'street': 'Sheikh Zayed Road', 'city': 'Dubai'})
    Partner = env['res.partner'].with_company(company)

    def partner(name, state=None, vat=False, country=uae, is_company=True, **values):
        return Partner.create({'name': name, 'country_id': country.id, 'vat': vat, 'is_company': is_company,
                               'state_id': state and env.ref(state).id, **values})

    r = {'company': company}
    r['du_trading'] = partner('Jumeirah Trading LLC', 'base.state_ae_du', '100234567800003', street='Al Wasl Road')
    r['az_retail'] = partner('Corniche Retail LLC', 'base.state_ae_az', '100345678900003', street='Corniche Road')
    r['sh_person'] = partner('Sharjah Customer', 'base.state_ae_sh', is_company=False)
    r['us_customer'] = partner('Boston Imports Inc', country=env.ref('base.us'))
    r['du_vendor'] = partner('Deira Supplies LLC', 'base.state_ae_du', '100456789000003')
    r['de_vendor'] = partner('Berlin Software GmbH', country=env.ref('base.de'))
    r['cn_vendor'] = partner('Shenzhen Electronics Ltd', country=env.ref('base.cn'))
    product = env['product.product'].with_company(company).create({
        'name': 'Office Chair', 'taxes_id': [Command.clear()], 'supplier_taxes_id': [Command.clear()]})
    r['product'] = product
    day = '%04d-%02d-%%02d' % (year, month)

    def document(name, move_type, partner_, lines, date=10, post=True, **values):
        move = env['account.move'].with_company(company).create({
            'move_type': move_type, 'partner_id': partner_.id, 'invoice_date': day % date, 'date': day % date,
            'company_id': company.id,
            'invoice_line_ids': [Command.create({
                'product_id': product.id, 'name': product.name, 'quantity': 1, 'price_unit': price,
                'tax_ids': [Command.set(tax.ids)],
            }) for price, tax in lines],
            **values,
        })
        if post:
            move.action_post()
        r[name] = move
        return move

    dubai, abu_dhabi = ref('uae_sale_tax_5_dubai'), ref('uae_sale_tax_5_abu_dhabi')
    # box 1b Dubai: 10,000 + 2,000 (a Sharjah customer taxed in Dubai) - credit note 1,000
    document('inv_du', 'out_invoice', r['du_trading'], [(10000, dubai)], date=2)
    document('inv_sh', 'out_invoice', r['sh_person'], [(2000, dubai)], date=3)
    document('cn_du', 'out_refund', r['du_trading'], [(1000, dubai)], date=20, reversed_entry_id=r['inv_du'].id)
    # box 1a Abu Dhabi: 4,000
    document('inv_az', 'out_invoice', r['az_retail'], [(4000, abu_dhabi)], date=4)
    # box 4 zero rated export: 3,000; box 5 exempt: 1,000
    document('inv_export', 'out_invoice', r['us_customer'], [(3000, ref('uae_export_tax'))], date=5)
    document('inv_exempt', 'out_invoice', r['du_trading'], [(1000, ref('uae_sale_tax_exempted'))], date=6)
    # box 9 standard rated expenses: 6,000
    document('bill_du', 'in_invoice', r['du_vendor'], [(6000, ref('uae_purchase_tax_5'))], date=7, ref='DS-778')
    # boxes 3 and 10: reverse charge on a service from abroad, 2,000
    document('bill_rc', 'in_invoice', r['de_vendor'], [(2000, ref('uae_purchase_tax_reverse_charge'))], date=8,
             ref='INV-DE-12')
    # boxes 6 and 10: import with postponed VAT, 8,000, customs declaration in the reference
    document('bill_import', 'in_invoice', r['cn_vendor'], [(8000, ref('uae_purchase_postponed_tax'))], date=9,
             ref='101-2026-0045678')
    return r
