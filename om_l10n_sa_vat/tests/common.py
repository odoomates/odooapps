from odoo import Command


def sa_vat_books(env, company):
    """Books of a Saudi company for October and November 2026: every box of the VAT return, a credit note of an
    invoice of October (filed) and one of November, an import with the VAT paid at customs, a reverse charge."""
    env = env(context=dict(env.context, tracking_disable=True))
    sa = env.ref('base.sa')
    company.write({'vat': '310123456700003', 'country_id': sa.id})
    template = env['account.chart.template'].with_company(company)

    def tax(xmlid):
        record = template.ref(xmlid)
        record.active = True
        return record

    taxes = {name: tax(xmlid) for name, xmlid in {
        'sale_15': 'sa_sales_tax_15',
        'healthcare': 'sa_private_healthcare_tax_0',
        'medicines': 'sa_medicines_tax_0',
        'export': 'sa_export_sales_tax_0',
        'exempt': 'sa_exempt_sales_tax_0',
        'purchase_15': 'sa_purchase_tax_15',
        'import_base': 'sa_import_tax_paid_15_paid_to_customs',
        'import_vat': 'sa_import_tax_paid_15_paid_to_customs_vat',
        'reverse_charge': 'sa_rcp_tax_15',
        'purchase_0': 'sa_purchases_tax_0',
        'purchase_exempt': 'sa_exempt_purchases_tax',
        'not_subject': 'sa_local_sales_tax_0',
    }.items()}
    Partner = env['res.partner']
    government = env.ref('om_l10n_sa_vat.partner_category_government')
    partners = {
        'b2b': Partner.create({'name': 'Najd Contracting', 'country_id': sa.id,
                               'vat': '300000000000003'}),
        'gov': Partner.create({'name': 'Ministry of Health', 'country_id': sa.id,
                               'vat': '300000000100003', 'category_id': [Command.set(government.ids)]}),
        'consumer': Partner.create({'name': 'Fahad Al-Harbi', 'country_id': sa.id}),
        'foreign': Partner.create({'name': 'Gulf Traders LLC', 'country_id': env.ref('base.ae').id}),
        'no_vat': Partner.create({'name': 'Qassim Supplies', 'country_id': sa.id,
                                  'additional_identifiers': {'SA_CRN': '1131000000'}}),
        'vendor': Partner.create({'name': 'Riyadh Office Supply', 'country_id': sa.id,
                                  'vat': '300000000200003'}),
        'foreign_vendor': Partner.create({'name': 'Berlin Software GmbH',
                                          'country_id': env.ref('base.de').id}),
    }

    def move(move_type, partner, date, lines, ref=None, post=True):
        record = env['account.move'].with_company(company).create({
            'move_type': move_type, 'partner_id': partners[partner].id, 'invoice_date': date, 'date': date,
            'ref': ref,
            'invoice_line_ids': [Command.create({'name': name, 'quantity': 1, 'price_unit': price,
                                                 'tax_ids': [Command.set(taxes[name].ids)]})
                                 for name, price in lines],
        })
        if post:
            record.action_post()
        return record

    def refund(invoice, date, amount):
        note = env['account.move'].with_company(company).create({
            'move_type': 'out_refund', 'partner_id': invoice.partner_id.id, 'invoice_date': date, 'date': date,
            'reversed_entry_id': invoice.id, 'l10n_sa_reason': 'BR-KSA-17-reason-4',
            'invoice_line_ids': [Command.create({'name': 'sale_15', 'quantity': 1, 'price_unit': amount,
                                                 'tax_ids': [Command.set(taxes['sale_15'].ids)]})],
        })
        note.action_post()
        return note

    moves = {
        'october': move('out_invoice', 'b2b', '2026-10-20', [('sale_15', 1000.0)]),
        'b2b': move('out_invoice', 'b2b', '2026-11-03', [('sale_15', 10000.0)]),
        'gov': move('out_invoice', 'gov', '2026-11-04', [('sale_15', 4000.0)]),
        'healthcare': move('out_invoice', 'consumer', '2026-11-05', [('healthcare', 2000.0)]),
        'medicines': move('out_invoice', 'b2b', '2026-11-06', [('medicines', 3000.0)]),
        'export': move('out_invoice', 'foreign', '2026-11-07', [('export', 5000.0)]),
        'exempt': move('out_invoice', 'b2b', '2026-11-08', [('exempt', 1000.0)]),
        'no_vat': move('out_invoice', 'no_vat', '2026-11-09', [('sale_15', 800.0)]),
        'bill': move('in_invoice', 'vendor', '2026-11-10', [('purchase_15', 6000.0)], ref='INV-77'),
        'import': move('in_invoice', 'foreign_vendor', '2026-11-11',
                       [('import_base', 8000.0), ('import_vat', 1200.0)], ref='CUSTOMS 1447-0021'),
        'reverse_charge': move('in_invoice', 'foreign_vendor', '2026-11-12', [('reverse_charge', 2000.0)],
                               ref='DE-55'),
        'purchase_0': move('in_invoice', 'vendor', '2026-11-13', [('purchase_0', 500.0)], ref='INV-78'),
        'purchase_exempt': move('in_invoice', 'vendor', '2026-11-14', [('purchase_exempt', 700.0)], ref='INV-79'),
    }
    moves['refund_october'] = refund(moves['october'], '2026-11-15', 1000.0)
    moves['refund_november'] = refund(moves['b2b'], '2026-11-16', 500.0)
    return {'company': company, 'taxes': taxes, 'partners': partners, 'moves': moves}
