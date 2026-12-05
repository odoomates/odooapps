from odoo import Command

from odoo.addons.om_l10n_in_gstr1.models import gstin as gstin_tools


def valid_gstin(first14):
    return first14 + gstin_tools.check_character(first14)


def gst_books(env, company, year=2026, month=11):
    """Sales and purchases of one month for an Indian company in Kerala: intra/inter-state B2B, reverse charge,
    SEZ, deemed export, B2CL, B2CS, exports, credit and debit notes, nil rated / exempt / non-GST, a cancelled
    invoice, imports and reverse charge purchases. Returns the records by name."""
    ref = env['account.chart.template'].with_company(company).ref
    state = env.ref
    india = env.ref('base.in')
    company.write({
        'state_id': state('base.state_in_kl').id, 'country_id': india.id,
        'vat': valid_gstin('32AAFCO1234A1Z'), 'l10n_in_gst_registration_type': 'regular',
        'l10n_in_hsn_code_digit': '6', 'street': 'MG Road', 'city': 'Kochi', 'zip': '682016',
    })
    Partner = env['res.partner'].with_company(company)

    def partner(name, state_xmlid=None, vat=False, treatment=False, country=india):
        values = {'name': name, 'country_id': country.id, 'vat': vat}
        if state_xmlid:
            values['state_id'] = state(state_xmlid).id
        record = Partner.create(values)
        if treatment:
            record.l10n_in_gst_treatment = treatment
        return record

    r = {'company': company}
    r['reg_kl'] = partner('Kochi Traders', 'base.state_in_kl', valid_gstin('32AABCK1111A1Z'), 'regular')
    r['reg_ka'] = partner('Bengaluru Retail', 'base.state_in_ka', valid_gstin('29AABCB2222B1Z'), 'regular')
    r['comp_tn'] = partner('Chennai Composition Store', 'base.state_in_tn', valid_gstin('33AABCC3333C1Z'),
                           'composition')
    r['sez'] = partner('Tamil Nadu SEZ Unit', 'base.state_in_tn', valid_gstin('33AABCS4444D1Z'),
                       'special_economic_zone')
    r['deemed'] = partner('Kerala EOU', 'base.state_in_kl', valid_gstin('32AABCE5555E1Z'), 'deemed_export')
    r['unreg_ka'] = partner('Mysuru Consumer', 'base.state_in_ka', treatment='consumer')
    r['unreg_kl'] = partner('Thrissur Consumer', 'base.state_in_kl', treatment='consumer')
    r['foreign'] = partner('Boston Imports LLC', country=env.ref('base.us'), treatment='overseas')
    r['vendor_kl'] = partner('Ernakulam Supplies', 'base.state_in_kl', valid_gstin('32AABCV6666F1Z'), 'regular')
    r['vendor_mh'] = partner('Mumbai Components', 'base.state_in_mh', valid_gstin('27AABCM7777G1Z'), 'regular')
    r['vendor_unreg'] = partner('Local Transporter', 'base.state_in_kl', treatment='unregistered')
    r['vendor_foreign'] = partner('Berlin Software GmbH', country=env.ref('base.de'), treatment='overseas')

    unit = env.ref('uom.product_uom_unit')
    Product = env['product.product'].with_company(company)
    r['laptop'] = Product.create({'name': 'Laptop', 'l10n_in_hsn_code': '84713010', 'uom_id': unit.id,
                                  'type': 'consu', 'taxes_id': [Command.clear()],
                                  'supplier_taxes_id': [Command.clear()]})
    r['service'] = Product.create({'name': 'Support Service', 'l10n_in_hsn_code': '998314', 'type': 'service',
                                   'uom_id': unit.id, 'taxes_id': [Command.clear()],
                                   'supplier_taxes_id': [Command.clear()]})
    r['rice'] = Product.create({'name': 'Rice', 'l10n_in_hsn_code': '100630', 'uom_id': unit.id,
                                'type': 'consu', 'taxes_id': [Command.clear()],
                                'supplier_taxes_id': [Command.clear()]})
    day = '%04d-%02d-%%02d' % (year, month)

    def document(name, move_type, partner_, lines, date=10, post=True, **values):
        move = env['account.move'].with_company(company).create({
            'move_type': move_type, 'partner_id': partner_.id, 'invoice_date': day % date, 'date': day % date,
            'company_id': company.id,
            'invoice_line_ids': [Command.create({
                'product_id': product.id, 'name': product.name, 'quantity': quantity, 'price_unit': price,
                'tax_ids': [Command.set(tax.ids)],
            }) for product, quantity, price, tax in lines],
            **values,
        })
        if post:
            move.action_post()
        r[name] = move
        return move

    laptop, service, rice = r['laptop'], r['service'], r['rice']
    # B2B intra-state: 10 x 1,000 at 18 % -> CGST 900 + SGST 900
    document('inv_b2b_intra', 'out_invoice', r['reg_kl'], [(laptop, 10, 1000, ref('sgst_sale_18'))], date=2)
    # B2B inter-state, two rates: 20,000 at 18 % IGST and 5,000 at 5 % IGST
    document('inv_b2b_inter', 'out_invoice', r['reg_ka'], [
        (laptop, 20, 1000, ref('igst_sale_18')), (rice, 100, 50, ref('igst_sale_5'))], date=3)
    # B2B with reverse charge: 8,000 at 18 % IGST
    document('inv_b2b_rcm', 'out_invoice', r['reg_ka'], [(service, 1, 8000, ref('igst_sale_18_rc'))], date=4)
    # B2B to a composition dealer in another state: 7,000 at 18 % IGST
    document('inv_comp', 'out_invoice', r['comp_tn'], [(laptop, 7, 1000, ref('igst_sale_18'))], date=4)
    # SEZ with payment of tax: 15,000 at 18 % IGST; without payment (LUT): 12,000
    document('inv_sez_wp', 'out_invoice', r['sez'], [(laptop, 15, 1000, ref('igst_sale_18'))], date=5)
    document('inv_sez_wop', 'out_invoice', r['sez'], [(laptop, 12, 1000, ref('igst_sale_18_sez_lut'))], date=5)
    # deemed export, intra-state: 6,000 at 18 %
    document('inv_deemed', 'out_invoice', r['deemed'], [(laptop, 6, 1000, ref('sgst_sale_18'))], date=6)
    # B2CL: inter-state to a consumer, 150,000 at 18 % IGST (above 1 lakh)
    document('inv_b2cl', 'out_invoice', r['unreg_ka'], [(laptop, 150, 1000, ref('igst_sale_18'))], date=7)
    # B2CS: inter-state small 5,000 at 18 % IGST; intra-state 3,000 at 18 % and 2,000 at 5 %
    document('inv_b2cs_inter', 'out_invoice', r['unreg_ka'], [(laptop, 5, 1000, ref('igst_sale_18'))], date=8)
    document('inv_b2cs_intra', 'out_invoice', r['unreg_kl'], [
        (laptop, 3, 1000, ref('sgst_sale_18')), (rice, 40, 50, ref('sgst_sale_5'))], date=8)
    # exports with payment (50,000 at 18 % IGST) and under LUT (40,000)
    port = env['l10n_in.port.code'].search([('code', '=', 'INCOK1')], limit=1)
    document('inv_exp_wp', 'out_invoice', r['foreign'], [(laptop, 50, 1000, ref('igst_sale_18_exp'))], date=9,
             l10n_in_shipping_bill_number='1234567', l10n_in_shipping_bill_date=day % 12,
             l10n_in_shipping_port_code_id=port.id)
    document('inv_exp_wop', 'out_invoice', r['foreign'], [(service, 1, 40000, ref('igst_sale_18_exp_lut'))],
             date=9)
    # nil rated / exempt / non-GST
    document('inv_exempt', 'out_invoice', r['reg_kl'], [(rice, 80, 50, ref('exempt_sale'))], date=11)
    document('inv_nil', 'out_invoice', r['unreg_ka'], [(rice, 50, 50, ref('nil_rated_sale'))], date=11)
    document('inv_non_gst', 'out_invoice', r['unreg_kl'], [(rice, 30, 50, ref('non_gst_supplies_sale'))], date=11)
    # credit notes: CDNR on the inter-state B2B invoice (2,000 at 18 %), CDNUR on the B2CL invoice (10,000),
    # B2CS credit note intra-state (1,000 at 18 %); debit note CDNR (500 at 18 %)
    document('cn_b2b', 'out_refund', r['reg_ka'], [(laptop, 2, 1000, ref('igst_sale_18'))], date=20,
             reversed_entry_id=r['inv_b2b_inter'].id)
    document('cn_b2cl', 'out_refund', r['unreg_ka'], [(laptop, 10, 1000, ref('igst_sale_18'))], date=21,
             reversed_entry_id=r['inv_b2cl'].id)
    document('cn_b2cs', 'out_refund', r['unreg_kl'], [(laptop, 1, 1000, ref('sgst_sale_18'))], date=21,
             reversed_entry_id=r['inv_b2cs_intra'].id)
    document('dn_b2b', 'out_invoice', r['reg_kl'], [(service, 1, 500, ref('sgst_sale_18'))], date=22,
             debit_origin_id=r['inv_b2b_intra'].id)
    # an invoice posted then cancelled
    cancelled = document('inv_cancel', 'out_invoice', r['reg_kl'], [(laptop, 1, 1000, ref('sgst_sale_18'))],
                         date=23)
    cancelled.button_draft()
    cancelled.button_cancel()

    # purchases: regular ITC intra (10,000 at 18 %) and inter (20,000 at 18 % IGST)
    document('bill_intra', 'in_invoice', r['vendor_kl'], [(laptop, 10, 1000, ref('sgst_purchase_18'))], date=5)
    document('bill_inter', 'in_invoice', r['vendor_mh'], [(laptop, 20, 1000, ref('igst_purchase_18'))], date=6)
    # reverse charge from an unregistered transporter: 5,000 at 18 % (CGST 450 + SGST 450)
    document('bill_rcm', 'in_invoice', r['vendor_unreg'], [(service, 1, 5000, ref('sgst_purchase_18_rc'))],
             date=7)
    # import of services (reverse charge): 10,000 at 18 % IGST; import of goods: 30,000 at 18 % IGST
    document('bill_imp_service', 'in_invoice', r['vendor_foreign'],
             [(service, 1, 10000, ref('igst_purchase_18_service_rc'))], date=8)
    document('bill_imp_goods', 'in_invoice', r['vendor_foreign'], [(laptop, 30, 1000, ref('igst_purchase_18'))],
             date=8)
    # exempt (3,000 intra), nil rated (2,000 inter), non-GST (1,000 intra) purchases
    document('bill_exempt', 'in_invoice', r['vendor_kl'], [(rice, 60, 50, ref('exempt_purchase'))], date=12)
    document('bill_nil', 'in_invoice', r['vendor_mh'], [(rice, 40, 50, ref('nil_rated_purchase'))], date=12)
    document('bill_non_gst', 'in_invoice', r['vendor_kl'], [(rice, 20, 50, ref('non_gst_supplies_purchase'))],
             date=12)
    # vendor credit note: 1,000 at 18 % intra-state
    document('bill_refund', 'in_refund', r['vendor_kl'], [(laptop, 1, 1000, ref('sgst_purchase_18'))], date=25,
             reversed_entry_id=r['bill_intra'].id)
    return r
