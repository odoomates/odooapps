import io
import json
import re

from werkzeug.datastructures import FileStorage
from werkzeug.exceptions import UnprocessableEntity

from odoo import http
from odoo.http import request
from odoo.http.stream import content_disposition

# limits of the exported table, a comparison is a few columns of a few hundred rows
MAX_COLUMNS = 50
MAX_ROWS = 5000
SHEET_NAME_FORBIDDEN = re.compile(r'[\[\]:*?/\\]')


class CompareExport(http.Controller):

    @http.route('/om_web_compare/export_xlsx', type='http', auth='user', readonly=True)
    def export_xlsx(self, data, **kw):
        """ Excel file of the comparison shown on screen.

        ``data`` is a JSON object with ``title``, ``columns`` (names of the records) and
        ``sections``: a list of ``title`` and ``rows``, each row with ``label``, ``cells`` (texts in
        the order of the columns), ``diff`` (the values differ) and ``best`` (indexes of the best
        cells). """
        import xlsxwriter  # noqa: PLC0415
        table = json.load(data) if isinstance(data, FileStorage) else json.loads(data)
        if not isinstance(table, dict) or not table.get('columns'):
            raise UnprocessableEntity(request.env._("No data to export"))
        columns = [str(name) for name in table['columns'][:MAX_COLUMNS]]
        title = str(table.get('title') or request.env._("Comparison"))

        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet(SHEET_NAME_FORBIDDEN.sub(' ', title)[:31].strip() or 'Comparison')
        header = workbook.add_format({'bold': True, 'bg_color': '#E8DFEC', 'text_wrap': True, 'valign': 'top'})
        section = workbook.add_format({'bold': True, 'bg_color': '#F6F1F7'})
        label = workbook.add_format({'bold': True, 'text_wrap': True, 'valign': 'top'})
        plain = workbook.add_format({'text_wrap': True, 'valign': 'top'})
        diff = workbook.add_format({'text_wrap': True, 'valign': 'top', 'bg_color': '#FFF4D6'})
        best = workbook.add_format({'text_wrap': True, 'valign': 'top', 'bg_color': '#D1FAE5', 'bold': True})

        sheet.set_column(0, 0, 28)
        sheet.set_column(1, len(columns), 30)
        sheet.write(0, 0, title, header)
        for index, name in enumerate(columns, start=1):
            sheet.write(0, index, name, header)
        sheet.freeze_panes(1, 1)
        row_index = 1
        for item in table.get('sections') or []:
            if row_index > MAX_ROWS:
                break
            if item.get('title'):
                sheet.merge_range(row_index, 0, row_index, len(columns), str(item['title']), section)
                row_index += 1
            for row in item.get('rows') or []:
                if row_index > MAX_ROWS:
                    break
                best_cells = set(row.get('best') or [])
                sheet.write(row_index, 0, str(row.get('label') or ''), label)
                for index, value in enumerate((row.get('cells') or [])[:len(columns)]):
                    style = best if index in best_cells else diff if row.get('diff') else plain
                    sheet.write(row_index, index + 1, str(value if value is not None else ''), style)
                row_index += 1
        workbook.close()
        return request.make_response(output.getvalue(), headers=[
            ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
            ('Content-Disposition', content_disposition(f'{title}.xlsx')),
        ])
