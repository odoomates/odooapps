"""The Excel working paper of the Hungarian VAT return: the lines of the form, the purchase invoices per supplier
(2665M), the journal items behind the lines, the adjustments and the checks."""
import io

import xlsxwriter

from odoo.tools.binary import BinaryBytes


def build(record, filename):
    output = io.BytesIO()
    workbook = xlsxwriter.Workbook(output, {'in_memory': True})
    title = workbook.add_format({'bold': True, 'font_size': 14})
    bold = workbook.add_format({'bold': True})
    header = workbook.add_format({'bold': True, 'bg_color': '#EDE7F1', 'border': 1, 'text_wrap': True})
    section = workbook.add_format({'bold': True, 'bg_color': '#F6F3F8'})
    number = workbook.add_format({'num_format': '#,##0'})
    date = workbook.add_format({'num_format': 'yyyy-mm-dd'})

    def write(sheet, row, values):
        for column, value in enumerate(values):
            if value is None or value is False or value == '':
                continue
            if isinstance(value, (int, float)):
                sheet.write_number(row, column, value, number)
            elif hasattr(value, 'strftime'):
                sheet.write_datetime(row, column, value, date)
            else:
                sheet.write_string(row, column, str(value))

    sheet = workbook.add_worksheet(record.env._("Form 65")[:31])
    sheet.set_column(0, 0, 8)
    sheet.set_column(1, 1, 90)
    sheet.set_column(2, 5, 16)
    sheet.write(0, 0, record.name, title)
    for row, (label, value) in enumerate((
            (record.env._("Company"), record.company_id.name), (record.env._("Tax Number"), record.vat or ''),
            (record.env._("Period"), '%s - %s' % (record.date_from, record.date_to)), (record.env._("Due Date"),
                                                                                       str(record.date_due)),
            (record.env._("NAV Receipt Number"), record.reference or '')), start=2):
        sheet.write(row, 0, label, bold)
        sheet.write(row, 1, value)
    sheet.write_row(8, 0, [record.env._("Line"), record.env._("Description"),
                           record.env._("Of which (a), thousand HUF"), record.env._("Base (b), thousand HUF"),
                           record.env._("Tax (c), thousand HUF"), record.env._("Note")], header)
    row = 8
    sections = dict(record.env['om.l10n.hu.vat.line']._fields['section']._description_selection(record.env))
    for key, lines in record.line_ids.sorted('sequence').grouped('section').items():
        row += 1
        sheet.write_row(row, 0, ['', sections[key]], section)
        for line in lines:
            row += 1
            write(sheet, row, [line.box, line.name, line.adjustment if line.has_adjustment else None,
                               line.base if line.has_base else None, line.tax if line.has_tax else None, line.note])

    sheet = workbook.add_worksheet(record.env._("2665M")[:31])
    sheet.set_column(0, 14, 16)
    sheet.write_row(0, 0, [
        record.env._("Supplier"), record.env._("Tax Number (8 digits)"), record.env._("Sheet"), record.env._("Type"),
        record.env._("Invoice Number"), record.env._("Original Invoice"),
        record.env._("Issue Date"), record.env._("Date of Supply"), record.env._("Base (HUF)"),
        record.env._("VAT (HUF)"), record.env._("Deducted 5% (HUF)"),
        record.env._("Deducted 18% (HUF)"), record.env._("Deducted 27% (HUF)")], header)
    for row, invoice in enumerate(record.invoice_ids, start=1):
        write(sheet, row, [
            invoice.partner_id.name, invoice.partner_number, invoice.sheet, invoice.row_type, invoice.number,
            invoice.origin_number, invoice.issue_date, invoice.delivery_date, invoice.base, invoice.tax,
            invoice.deducted_5, invoice.deducted_18, invoice.deducted_27])

    sheet = workbook.add_worksheet(record.env._("2665M Totals")[:31])
    sheet.set_column(0, 8, 18)
    sheet.write_row(0, 0, [
        record.env._("Supplier"), record.env._("Tax Number (8 digits)"), record.env._("Sheet"),
        record.env._("Invoices"), record.env._("Base (b), thousand HUF"),
        record.env._("Tax (c), thousand HUF"), record.env._("Deducted 5%"), record.env._("Deducted 18%"),
        record.env._("Deducted 27%")], header)
    for row, partner in enumerate(record._hu_partner_totals(), start=1):
        write(sheet, row, [partner['partner'], partner['number'], partner['sheet'], partner['count'], partner['base'],
                           partner['tax'], partner['deducted_5'], partner['deducted_18'], partner['deducted_27']])

    sheet = workbook.add_worksheet(record.env._("Transactions")[:31])
    sheet.set_column(0, 9, 18)
    sheet.write_row(0, 0, [record.env._("Line"), record.env._("Column"), record.env._("Date"), record.env._("Entry"),
                           record.env._("Reference"), record.env._("Partner"),
                           record.env._("Tax Number"), record.env._("Label"), record.env._("Account"),
                           record.env._("Value (HUF)")], header)
    columns = {'adjustment': 'a', 'base': 'b', 'tax': 'c'}
    for row, (box, column, item, value) in enumerate(sorted(
            record._hu_entries(), key=lambda entry: (entry[0], entry[1], entry[2].date, entry[2].id)), start=1):
        partner = item.move_id.commercial_partner_id
        write(sheet, row, [box, columns[column], item.date, item.move_id.name, item.move_id.ref, partner.name,
                           partner.vat, item.name, item.account_id.code, value])

    sheet = workbook.add_worksheet(record.env._("Adjustments")[:31])
    sheet.set_column(0, 5, 24)
    reasons = dict(record.env['om.l10n.hu.vat.adjustment']._fields['reason']._description_selection(record.env))
    sheet.write_row(0, 0, [record.env._("Line"), record.env._("Reason"), record.env._("Of which (a), thousand HUF"),
                           record.env._("Base (b), thousand HUF"),
                           record.env._("Tax (c), thousand HUF"), record.env._("Note")], header)
    for row, adjustment in enumerate(record.adjustment_ids, start=1):
        write(sheet, row, [adjustment.line_id.box, reasons.get(adjustment.reason), adjustment.adjustment,
                           adjustment.base, adjustment.tax, adjustment.note])

    sheet = workbook.add_worksheet(record.env._("Checks")[:31])
    sheet.set_column(0, 0, 14)
    sheet.set_column(1, 1, 110)
    severities = dict(record.env['om.l10n.hu.vat.check']._fields['severity']._description_selection(record.env))
    sheet.write_row(0, 0, [record.env._("Level"), record.env._("Check"), record.env._("Reviewed")], header)
    for row, check in enumerate(record.check_ids, start=1):
        write(sheet, row, [severities.get(check.severity), check.message,
                           record.env._("Yes") if check.reviewed else ''])
    workbook.close()
    return BinaryBytes(output.getvalue(), filename)
