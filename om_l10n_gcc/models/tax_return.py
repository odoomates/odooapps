from odoo import api, models

from . import gcc


class OmTaxReturnMixin(models.AbstractModel):
    _inherit = 'om.tax.return.mixin'

    def _om_gcc_country(self):
        """The GCC country (lower case code) of the company of the return, or False."""
        country = (self.company_id.account_fiscal_country_id.code or '').lower()
        return country if country in gcc.COUNTRIES else False

    def _om_due_date(self, date_to):
        country = self._om_gcc_country()
        return (country and gcc.due_date(country, date_to)) or super()._om_due_date(date_to)

    @api.model
    def _om_gcc_boxes(self):
        """{code of a report line: its place in the GCC VAT agreement (a key of ``gcc.CATEGORIES``)}. A country module adds
        the boxes of its own return."""
        return dict(gcc.BOXES)

    def _om_gcc_categories(self):
        """{report line of the return: category} of the boxes of the return known by ``_om_gcc_boxes``."""
        boxes = self._om_gcc_boxes()
        return {line: boxes[line.code] for line in self._om_report_lines() if line.code in boxes}

    def _om_check_values(self):
        checks = super()._om_check_values()
        country = self._om_gcc_country()
        if not country:
            return checks
        _ = self.env._
        company = self.company_id
        if company.vat and gcc.tax_number_problem(country, company.vat) == 'format':
            checks.append({
                'severity': 'warning', 'code': 'gcc_company_vat',
                'message': _("The tax number %(vat)s of %(company)s does not have the usual format of %(country)s.",
                             vat=company.vat, company=company.name, country=company.account_fiscal_country_id.name),
                'move_id': False, 'partner_id': company.partner_id.id,
            })
        labels = gcc.CATEGORIES
        gcc_countries = {code.upper() for code in gcc.COUNTRIES}
        for report_line, category in self._om_gcc_categories().items():
            if category not in gcc.FOREIGN_PARTNER:
                continue
            moves = self.env['account.move'].union(
                [item.move_id for item, _column, _value in self._om_box_items(report_line)])
            for move in moves:
                partner = move.commercial_partner_id
                partner_country = partner.country_id.code
                if partner_country == company.account_fiscal_country_id.code:
                    message = _("%(move)s is in the box %(box)s (%(category)s), but %(partner)s is in %(country)s.",
                                move=move.display_name, box=report_line.name, category=str(labels[category]),
                                partner=partner.display_name, country=partner.country_id.name)
                elif category in gcc.GCC_PARTNER and (partner_country not in gcc_countries or not partner.vat):
                    message = _("%(move)s is in the box %(box)s (%(category)s): %(partner)s needs a tax number and "
                                "an address in another GCC state.",
                                move=move.display_name, box=report_line.name, category=str(labels[category]),
                                partner=partner.display_name)
                else:
                    continue
                checks.append({'severity': 'warning', 'code': 'gcc_partner_country', 'message': message,
                               'move_id': move.id, 'partner_id': partner.id})
        return checks
