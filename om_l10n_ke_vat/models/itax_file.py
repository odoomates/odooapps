"""The iTax sheets of the VAT3 return: one CSV file per section of the VAT3 Excel template of KRA, to import into
the template before uploading it on iTax.

The sections and their columns follow the VAT3 template as described in public guides of the template (sections B
to L); they are not checked against the template of the current version (UNCONFIRMED): the order of the columns
of a section is the order of the template, the files have no header row (the template imports the rows into its
own sheets), the dates are written dd/mm/yyyy and the amounts with two decimals and no thousands separator.

Each invoice, bill or credit note of a box of the return is one row, with its taxable value and its VAT in the box;
a credit note gives negative amounts and names the invoice it corrects (Relevant Invoice Number and Date).
"""
import csv
import io
import zipfile

# file name, the boxes of the Kenyan tax report it lists, the kind of rows
SHEETS = [
    ('B_General_Rated_Sales', ('box_1',), 'sale_vat'),
    ('C_Other_Rated_Sales', ('box_2',), 'sale_vat'),
    ('D1_Zero_Rated_Local_Sales', ('box_3',), 'sale_zero_local'),
    ('D2_Zero_Rated_Exports', ('box_3',), 'sale_zero_export'),
    ('E_Exempt_Sales', ('box_4',), 'sale_exempt'),
    ('F_General_Rated_Purchases', ('box_7',), 'purchase_vat'),
    ('G_Other_Rated_Purchases', ('box_8',), 'purchase_vat'),
    ('H_Zero_Rated_Purchases', ('box_9',), 'purchase_zero'),
    ('I_Exempt_Purchases', ('box_10',), 'purchase_exempt'),
    ('J_Imported_Services', ('box_13',), 'imported_services'),
]
BOXES_OF_SHEETS = {box for _name, boxes, _kind in SHEETS for box in boxes}
# the column titles of each kind of rows, in the order of the template (for the user guide and the tests)
COLUMNS = {
    'sale_vat': ['PIN of Purchaser', 'Name of Purchaser', 'ETR Serial Number', 'Invoice Date', 'Invoice Number',
                 'Description of Goods/Services', 'Taxable Value (Ksh)', 'Amount of VAT (Ksh)',
                 'Relevant Invoice Number', 'Relevant Invoice Date'],
    'sale_zero_local': ['Type of Sales', 'PIN of Purchaser', 'Name of Purchaser', 'ETR Serial Number',
                        'Invoice Date', 'Invoice Number', 'Description of Goods/Services', 'Relevant Paragraph',
                        'Exemption Certificate Number', 'Taxable Value (Ksh)'],
    'sale_zero_export': ['PIN of Purchaser', 'Name of Purchaser', 'ETR Serial Number', 'Invoice Date',
                         'Invoice Number', 'Type of Exports', 'Description of Goods/Services', 'Custom Entry Number',
                         'Port of Exit', 'Destination Country', 'Relevant Paragraph', 'Taxable Value (Ksh)'],
    'sale_exempt': ['PIN of Purchaser', 'Name of Purchaser', 'ETR Serial Number', 'Invoice Date', 'Invoice Number',
                    'Description of Goods/Services', 'Sales Value (Ksh)'],
    'purchase_vat': ['Type of Purchase', 'PIN of Supplier', 'Name of Supplier', 'Invoice Date', 'Invoice Number',
                     'Description of Goods/Services', 'Custom Entry Number', 'Taxable Value (Ksh)',
                     'Amount of VAT (Ksh)', 'Relevant Invoice Number', 'Relevant Invoice Date'],
    'purchase_zero': ['Type of Purchases', 'PIN of Supplier', 'Name of Supplier', 'Invoice Date', 'Invoice Number',
                      'Type of Imports', 'Description of Goods/Services', 'Custom Entry Number',
                      'Taxable Value (Ksh)'],
    'purchase_exempt': ['Type of Purchase', 'PIN of Supplier', 'Name of Supplier', 'Invoice Date', 'Invoice Number',
                        'Description of Goods/Services', 'Custom Entry Number', 'Taxable Value (Ksh)'],
    'imported_services': ['Name of Supplier', 'Description of Goods/Services', 'Transaction Date', 'Invoice Date',
                          'Invoice Number', 'Payment Registration Number', 'Amount of VAT Claimable (Ksh)'],
    'withholding': ['PIN of Withholder', 'Name of Withholder', 'Withholding Certificate Number',
                    'Date of Certificate', 'Amount of VAT Withheld (Ksh)'],
}
WITHHOLDING_SHEET = 'L_Withholding_VAT_Credits'


def _date(value):
    return value.strftime('%d/%m/%Y') if value else ''


def _amount(value):
    return '%.2f' % (value or 0.0)


def _is_foreign(partner):
    return bool(partner.country_id) and partner.country_id.code != 'KE'


def _description(move):
    lines = move.invoice_line_ids.filtered(lambda line: line.display_type == 'product')
    text = ' '.join((lines[:1].name or lines[:1].product_id.name or move.ref or '').split())
    return text[:100]


def _number(move):
    """the number of the document: ours for a sale, the number of the supplier for a bill"""
    if move.is_purchase_document(include_receipts=True):
        return move.ref or move.name
    return move.name


def _relevant(move):
    origin = move.reversed_entry_id
    if not origin or not move.move_type.endswith('_refund'):
        return ['', '']
    return [_number(origin), _date(origin.invoice_date or origin.date)]


def _etr(move):
    # the serial number of the control unit, when the Kenyan TIMS module of Odoo Community signed the invoice
    return move['l10n_ke_cu_serial_number'] or '' if 'l10n_ke_cu_serial_number' in move._fields else ''


def _row(kind, move, figures):
    partner = move.commercial_partner_id
    pin = (partner.vat or '').strip()
    date = _date(move.invoice_date or move.date)
    base, tax = _amount(figures.get('base')), _amount(figures.get('tax'))
    if kind == 'sale_vat':
        return [pin, partner.name, _etr(move), date, _number(move), _description(move), base, tax, *_relevant(move)]
    if kind == 'sale_zero_local':
        return ['Local', pin, partner.name, _etr(move), date, _number(move), _description(move), '', '', base]
    if kind == 'sale_zero_export':
        return [pin, partner.name, _etr(move), date, _number(move), '', _description(move), '', '',
                partner.country_id.name or '', '', base]
    if kind == 'sale_exempt':
        return [pin, partner.name, _etr(move), date, _number(move), _description(move), base]
    purchase_type = 'Import' if _is_foreign(partner) else 'Local'
    if kind == 'purchase_vat':
        return [purchase_type, pin, partner.name, date, _number(move), _description(move), '', base, tax,
                *_relevant(move)]
    if kind == 'purchase_zero':
        return [purchase_type, pin, partner.name, date, _number(move), '', _description(move), '', base]
    if kind == 'purchase_exempt':
        return [purchase_type, pin, partner.name, date, _number(move), _description(move), '', base]
    # imported_services
    return [partner.name, _description(move), _date(move.date), date, _number(move), '', tax]


def sheet_rows(vat_return):
    """{file name: [rows]} of the return, the empty sections left out."""
    items = vat_return._om_ke_sheet_items()
    sheets = {}
    for name, boxes, kind in SHEETS:
        rows = []
        for box in boxes:
            for move, figures in sorted(items.get(box, {}).items(),
                                        key=lambda pair: (pair[0].invoice_date or pair[0].date, pair[0].name)):
                if kind == 'sale_zero_local' and _is_foreign(move.commercial_partner_id):
                    continue
                if kind == 'sale_zero_export' and not _is_foreign(move.commercial_partner_id):
                    continue
                if vat_return.currency_id.is_zero(figures.get('base', 0.0)) \
                        and vat_return.currency_id.is_zero(figures.get('tax', 0.0)):
                    continue
                rows.append(_row(kind, move, figures))
        if rows:
            sheets[name] = rows
    credits = [[(credit['partner'].vat or '').strip(), credit['partner'].name,
                credit['invoice'].l10n_ke_wh_certificate_number or '',
                _date(credit['invoice'].l10n_ke_wh_certificate_date), _amount(credit['amount'])]
               for credit in vat_return._om_ke_withholding_credits()]
    if credits:
        sheets[WITHHOLDING_SHEET] = credits
    return sheets


def build_zip(vat_return):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, rows in sheet_rows(vat_return).items():
            text = io.StringIO()
            csv.writer(text, lineterminator='\r\n').writerows(rows)
            archive.writestr('%s.csv' % name, text.getvalue())
    return buffer.getvalue()
