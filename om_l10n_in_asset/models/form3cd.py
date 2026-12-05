import io

import xlsxwriter

from odoo import models

# columns of the depreciation chart of clause 18 of Form 3CD (tax audit report)
FORM3CD_COLUMNS = [
    '(a) Description of asset / block of assets',
    '(b) Rate of depreciation (%)',
    '(c) Actual cost or written down value',
    '(ca) Adjustment to WDV under section 115BAC / 115BAA / 115BAD',
    '(cb) Adjustment to WDV of intangible asset (goodwill excluded)',
    '(cc) Adjusted written down value',
    '(d) Additions: date put to use',
    '(d) Additions: amount',
    '(d) Additions: used 180 days or more / less',
    '(d) Deductions: date',
    '(d) Deductions: moneys payable',
    '(e) Depreciation allowable: normal',
    '(e) Depreciation allowable: additional (section 32(1)(iia))',
    '(e) Depreciation allowable: total',
    '(f) Written down value at the end of the year',
]


class OmL10nInAssetYear(models.Model):
    _inherit = 'om.l10n.in.asset.year'

    def _get_form3cd_xlsx(self):
        """ Clause 18 of Form 3CD: one row per block with its totals, the additions and deductions below it with
        their dates. Columns (ca) and (cb) are left at zero: they apply to one assessment year only. """
        self.ensure_one()
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet('Clause 18')
        bold = workbook.add_format({'bold': True})
        title = workbook.add_format({'bold': True, 'font_size': 13})
        header = workbook.add_format({'bold': True, 'text_wrap': True, 'valign': 'top', 'border': 1,
                                      'bg_color': '#EDE7F0'})
        money = workbook.add_format({'num_format': '#,##0.00'})
        money_bold = workbook.add_format({'num_format': '#,##0.00', 'bold': True})
        day = workbook.add_format({'num_format': 'dd/mm/yyyy'})
        muted = workbook.add_format({'italic': True, 'font_color': '#666666'})

        sheet.write(0, 0, self.env._('Form 3CD - clause 18: particulars of depreciation allowable'), title)
        sheet.write(1, 0, self.env._('%(company)s, previous year %(year)s, assessment year %(ay)s',
                                     company=self.company_id.name, year=self.name, ay=self.assessment_year))
        row = 3
        for col, label in enumerate(FORM3CD_COLUMNS):
            sheet.write(row, col, label, header)
            sheet.set_column(col, col, 34 if col == 0 else 16)
        sheet.set_row(row, 60)
        row += 1
        for line in self.line_ids:
            sheet.write(row, 0, '%s%s' % (line.block_id.name, ' [%s]' % line.block_id.code
                                          if line.block_id.code else ''), bold)
            sheet.write_number(row, 1, line.rate)
            sheet.write_number(row, 2, line.opening_wdv, money_bold)
            sheet.write_number(row, 3, 0.0, money)
            sheet.write_number(row, 4, 0.0, money)
            sheet.write_number(row, 5, line.opening_wdv, money_bold)
            sheet.write_number(row, 7, line.additions_full + line.additions_half, money_bold)
            sheet.write_number(row, 10, line.deductions, money_bold)
            sheet.write_number(row, 11, line.normal_depreciation, money_bold)
            sheet.write_number(row, 12, line.additional_depreciation + line.additional_carry_used, money_bold)
            sheet.write_number(row, 13, line.depreciation, money_bold)
            sheet.write_number(row, 14, line.closing_wdv, money_bold)
            row += 1
            for detail in line.detail_ids.sorted(lambda d: (d.kind, d.date, d.id)):
                label = detail.name or detail.asset_id.display_name or ''
                sheet.write(row, 0, '    %s' % label)
                if detail.kind == 'addition':
                    sheet.write_datetime(row, 6, detail.date, day)
                    sheet.write_number(row, 7, detail.amount, money)
                    sheet.write(row, 8, self.env._('less than 180 days') if detail.half_rate
                                else self.env._('180 days or more'))
                else:
                    sheet.write_datetime(row, 9, detail.date, day)
                    sheet.write_number(row, 10, detail.amount, money)
                row += 1
            notes = []
            if line.additional_carry_used:
                notes.append(self.env._('Additional depreciation brought forward allowed: %s',
                                        line.additional_carry_used))
            if line.additional_carry_out:
                notes.append(self.env._('Additional depreciation carried forward: %s', line.additional_carry_out))
            if line.capital_gain:
                notes.append(self.env._('Short-term capital gain (section 50(1)): %s', line.capital_gain))
            if line.capital_loss:
                notes.append(self.env._('Block ceased, short-term capital loss (section 50(2)): %s',
                                        line.capital_loss))
            for note in notes:
                sheet.write(row, 0, '    %s' % note, muted)
                row += 1
        row += 1
        sheet.write(row, 0, self.env._('Total'), bold)
        for col, field_name in ((2, 'opening_wdv'), (5, 'opening_wdv'), (7, 'additions'), (10, 'deductions'),
                                (13, 'depreciation'), (14, 'closing_wdv')):
            sheet.write_number(row, col, self[field_name], money_bold)
        sheet.freeze_panes(4, 1)
        workbook.close()
        return output.getvalue()

    def action_export_form3cd(self):
        self.ensure_one()
        attachment = self.env['ir.attachment'].create({
            'name': 'Form3CD_clause18_%s_%s.xlsx' % (self.company_id.name.replace(' ', '_'), self.year),
            'raw': self._get_form3cd_xlsx(),
            'res_model': self._name,
            'res_id': self.id,
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=true' % attachment.id,
            'target': 'download',
        }
