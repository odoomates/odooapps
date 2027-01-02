import io

import xlsxwriter

from odoo import http
from odoo.http import request
from odoo.http.stream import content_disposition
from odoo.tools import format_date
from odoo.tools.osutil import clean_filename


class CostSheetExcel(http.Controller):

    @http.route('/om_cost_sheet/xlsx/<model("om.cost.sheet"):sheet>', type='http', auth='user', readonly=True)
    def cost_sheet_xlsx(self, sheet):
        sheet.check_access('read')
        filename = clean_filename(f"{sheet.name or sheet.title}.xlsx")
        return request.make_response(self._build(sheet), headers=[
            ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
            ('Content-Disposition', content_disposition(filename)),
        ])

    def _build(self, sheet):
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True, 'strings_to_formulas': False})
        page = workbook.add_worksheet(request.env._("Cost Sheet")[:31])
        if request.env['res.lang']._lang_get(request.env.lang or 'en_US').direction == 'rtl':
            page.right_to_left()
        money = '#,##0.' + '0' * sheet.currency_id.decimal_places if sheet.currency_id.decimal_places else '#,##0'
        price = '#,##0.' + '0' * request.env['decimal.precision'].precision_get('Product Price')
        formats = {
            'title': workbook.add_format({'bold': True, 'font_size': 14}),
            'head': workbook.add_format({'bold': True, 'bg_color': '#E8E1EC', 'text_wrap': True}),
            'group': workbook.add_format({'bold': True, 'bg_color': '#F7F4F9'}),
            'group_money': workbook.add_format({'bold': True, 'bg_color': '#F7F4F9', 'num_format': money}),
            'bold': workbook.add_format({'bold': True}),
            'total': workbook.add_format({'bold': True, 'top': 1}),
            'total_money': workbook.add_format({'bold': True, 'top': 1, 'num_format': money}),
            'money': workbook.add_format({'num_format': money}),
            'price': workbook.add_format({'num_format': price}),
            'quantity': workbook.add_format({'num_format': '#,##0.00####'}),
            'percent': workbook.add_format({'num_format': '0.00'}),
        }
        page.set_column(0, 0, 44)
        page.set_column(1, 8, 14)
        row = self._write_header(page, formats, sheet)
        row = self._write_costs(page, formats, sheet, row)
        row = self._write_price(page, formats, sheet, row)
        self._write_breaks(page, formats, sheet, row)
        workbook.close()
        return output.getvalue()

    def _write_header(self, page, formats, sheet):
        page.write(0, 0, sheet.display_name, formats['title'])
        rows = [
            (request.env._("Customer"), sheet.partner_id.display_name or ''),
            (request.env._("Product"), sheet.product_id.display_name or ''),
            (request.env._("Date"), format_date(request.env, sheet.date)),
            (request.env._("Currency"), sheet.currency_id.name),
        ]
        for row, (label, value) in enumerate(rows, 1):
            page.write(row, 0, label, formats['bold'])
            page.write(row, 1, value)
        page.write(5, 0, request.env._("Quantity"), formats['bold'])
        page.write_number(5, 1, sheet.quantity, formats['quantity'])
        page.write(5, 2, sheet.product_uom_id.name)
        return 7

    def _write_costs(self, page, formats, sheet, row):
        labels = [
            request.env._("Description"), request.env._("Basis"), request.env._("Quantity"),
            request.env._("Batch Size"), request.env._("Wastage (%)"), request.env._("Total Quantity"),
            request.env._("Unit"), request.env._("Unit Cost"), request.env._("Cost")]
        for column, label in enumerate(labels):
            page.write(row, column, label, formats['head'])
        row += 1
        basis = dict(request.env['om.cost.sheet.line']._fields['basis']._description_selection(request.env))
        for label, lines, amount in sheet._get_groups():
            page.write(row, 0, label, formats['group'])
            for column in range(1, 8):
                page.write_blank(row, column, None, formats['group'])
            page.write_number(row, 8, amount, formats['group_money'])
            row += 1
            for line in lines:
                page.write(row, 0, line.name)
                page.write(row, 1, basis[line.basis])
                page.write_number(row, 2, line.quantity, formats['quantity'])
                if line.basis == 'batch':
                    page.write_number(row, 3, line.batch_size, formats['quantity'])
                page.write_number(row, 4, line.wastage, formats['percent'])
                page.write_number(row, 5, line.total_quantity, formats['quantity'])
                page.write(row, 6, line.product_uom_id.name)
                page.write_number(row, 7, line.cost_unit, formats['price'])
                page.write_number(row, 8, line.subtotal, formats['money'])
                row += 1
        page.write(row, 0, request.env._("Direct Cost"), formats['bold'])
        page.write_number(row, 8, sheet.amount_direct, formats['money'])
        row += 1
        for overhead in sheet.overhead_ids:
            page.write(row, 0, overhead.name)
            page.write_number(row, 8, overhead.amount, formats['money'])
            row += 1
        page.write(row, 0, request.env._("Total Cost"), formats['total'])
        for column in range(1, 8):
            page.write_blank(row, column, None, formats['total'])
        page.write_number(row, 8, sheet.amount_cost, formats['total_money'])
        return row + 2

    def _write_price(self, page, formats, sheet, row):
        for label, value, style in (
            (request.env._("Cost per Unit"), sheet.unit_cost, 'price'),
            (request.env._("Price per Unit"), sheet.price_unit, 'price'),
            (request.env._("Total Price"), sheet.amount_price, 'money'),
            (request.env._("Margin"), sheet.margin, 'money'),
            (request.env._("Margin (%)"), sheet.margin_percent, 'percent'),
            (request.env._("Markup (%)"), sheet.markup_percent, 'percent'),
        ):
            page.write(row, 0, label, formats['bold'])
            page.write_number(row, 8, value, formats[style])
            row += 1
        return row + 1

    def _write_breaks(self, page, formats, sheet, row):
        if not sheet.break_ids:
            return
        labels = [
            request.env._("Quantity Breaks"), request.env._("Total Cost"), request.env._("Cost per Unit"),
            request.env._("Price per Unit"), request.env._("Total Price"), request.env._("Margin"),
            request.env._("Margin (%)")]
        for column, label in enumerate(labels):
            page.write(row, column, label, formats['head'])
        for line in sheet.break_ids:
            row += 1
            page.write_number(row, 0, line.quantity, formats['quantity'])
            page.write_number(row, 1, line.amount_cost, formats['money'])
            page.write_number(row, 2, line.unit_cost, formats['price'])
            page.write_number(row, 3, line.price_unit, formats['price'])
            page.write_number(row, 4, line.amount_price, formats['money'])
            page.write_number(row, 5, line.margin, formats['money'])
            page.write_number(row, 6, line.margin_percent, formats['percent'])
