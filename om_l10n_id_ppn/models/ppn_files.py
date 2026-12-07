"""The Retur Faktur Masukan XML: the vendor refunds of a month returning e-Faktur of suppliers, in the Coretax
template "Retur Faktur PM" v1.1 (sample of the DJP template page: InputTaxInvoiceReturn, TIN,
InputReturnDataList / InputReturnData / TransactionDocumentData and TransactionDetailsData with Rows and FooterRow).
No ORM here: the return gives plain data."""
from lxml import etree


def whole_rupiah(value):
    """``value`` rounded to the rupiah, half away from zero."""
    value = value or 0.0
    return (-1 if value < 0 else 1) * int(abs(value) + 0.5 + 1e-9)


def _amount(value):
    """Whole rupiah, as the Coretax samples write them."""
    return str(whole_rupiah(value))


def _quantity(value):
    value = value or 0.0
    return str(int(value)) if value == int(value) else ('%.4f' % value).rstrip('0').rstrip('.')


def build_retur_xml(data):
    """``data``: {'tin': str, 'returns': [{'number', 'seller_tin', 'date' (date), 'tax_base', 'other_tax_base',
    'vat', 'stlg', 'rows': [{'type', 'name', 'code', 'quantity', 'unit', 'unit_price', 'stlg_rate', 'discount',
    'tax_base', 'other_tax_base', 'other_check', 'vat', 'stlg'}]}]}."""
    root = etree.Element('InputTaxInvoiceReturn')
    etree.SubElement(root, 'TIN').text = data['tin']
    data_list = etree.SubElement(root, 'InputReturnDataList')
    for refund in data['returns']:
        item = etree.SubElement(data_list, 'InputReturnData')
        document = etree.SubElement(item, 'TransactionDocumentData')
        for tag, value in (
            ('InvoiceNumber', refund['number']),
            ('SellerTIN', refund['seller_tin']),
            ('ReturnDate', refund['date'].strftime('%d-%m-%Y')),
            ('ReturnTaxBase', _amount(refund['tax_base'])),
            ('ReturnOtherTaxBase', _amount(refund['other_tax_base'])),
            ('ReturnVAT', _amount(refund['vat'])),
            ('ReturnSTLG', _amount(refund['stlg'])),
        ):
            etree.SubElement(document, tag).text = value
        details = etree.SubElement(item, 'TransactionDetailsData')
        for row in refund['rows']:
            node = etree.SubElement(details, 'Rows')
            for tag, value in (
                ('Type', row['type']),
                ('Name', row['name']),
                ('Code', row['code']),
                ('Quantity', _quantity(row['quantity'])),
                ('Unit', row['unit']),
                ('UnitPrice', _amount(row['unit_price'])),
                ('STLGRate', _quantity(row['stlg_rate'])),
                ('ReturnQuantity', _quantity(row['quantity'])),
                ('ReturnDiscount', _amount(row['discount'])),
                ('ReturnTaxBase', _amount(row['tax_base'])),
                ('ReturnOtherTaxBase', _amount(row['other_tax_base'])),
                ('ReturnOtherTaxBaseCheck', 'true' if row['other_check'] else 'false'),
                ('ReturnVAT', _amount(row['vat'])),
                ('ReturnSTLG', _amount(row['stlg'])),
            ):
                etree.SubElement(node, tag).text = value
        footer = etree.SubElement(details, 'FooterRow')
        for tag, key in (('ReturnTaxBaseTotal', 'tax_base'), ('ReturnOtherTaxBaseTotal', 'other_tax_base'),
                         ('ReturnVATTotal', 'vat'), ('ReturnSTLGTotal', 'stlg')):
            etree.SubElement(footer, tag).text = _amount(sum(row[key] for row in refund['rows']))
    return etree.tostring(root, xml_declaration=True, encoding='UTF-8', pretty_print=True)
