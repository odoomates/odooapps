import csv
import io
from datetime import date

import xlsxwriter
from dateutil.relativedelta import relativedelta

from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_is_zero, float_round

from .res_company import TRANSPORT_MODES

MONTHS = [
    ('1', 'January'), ('2', 'February'), ('3', 'March'), ('4', 'April'), ('5', 'May'), ('6', 'June'),
    ('7', 'July'), ('8', 'August'), ('9', 'September'), ('10', 'October'), ('11', 'November'), ('12', 'December'),
]
SALE_TYPES = ('out_invoice', 'out_refund')
PURCHASE_TYPES = ('in_invoice', 'in_refund')


class OmIntrastatDeclaration(models.Model):
    _name = 'om.intrastat.declaration'
    _description = 'Intrastat Declaration'
    _inherit = ['mail.thread']
    _order = 'year desc, month_number desc, flow'
    _check_company_auto = True

    name = fields.Char(compute='_compute_name', store=True)
    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    year = fields.Integer(required=True, default=lambda self: self._default_period().year)
    month = fields.Selection(MONTHS, required=True, default=lambda self: str(self._default_period().month))
    month_number = fields.Integer(compute='_compute_dates', store=True)
    date_from = fields.Date(compute='_compute_dates', store=True)
    date_to = fields.Date(compute='_compute_dates', store=True)
    flow = fields.Selection(
        [('arrival', 'Arrivals'), ('dispatch', 'Dispatches')], required=True, default='dispatch',
        help="Arrivals: goods bought from (or returned by) partners in other member states.\n"
             "Dispatches: goods sold to (or returned to) partners in other member states.")
    state = fields.Selection([('draft', 'Draft'), ('done', 'Done')], default='draft', required=True, tracking=True)
    line_ids = fields.One2many('om.intrastat.declaration.line', 'declaration_id', string='Lines')
    missing_line_ids = fields.Many2many(
        'account.move.line', 'om_intrastat_declaration_missing_rel', 'declaration_id', 'move_line_id',
        string='Lines Without Commodity Code', copy=False,
        help="Invoice lines of goods in the period that could not be declared because neither the line, its "
             "product nor the product category has a commodity code.")
    missing_count = fields.Integer(compute='_compute_totals')
    line_count = fields.Integer(compute='_compute_totals')
    move_line_count = fields.Integer(compute='_compute_totals', string='Invoice Lines Count')
    total_value = fields.Monetary(compute='_compute_totals', string='Total Value')
    total_statistical_value = fields.Monetary(compute='_compute_totals', string='Total Statistical Value')
    total_net_mass = fields.Float(compute='_compute_totals', string='Total Net Mass (kg)', digits='Stock Weight')
    issues = fields.Text(compute='_compute_issues')
    export_format = fields.Selection(selection='_selection_export_format', default='xlsx', required=True)
    computed_on = fields.Datetime(readonly=True, copy=False)

    _period_unique = models.Constraint(
        'UNIQUE(company_id, year, month, flow)', "There is already a declaration of this flow for this month.")

    @api.model
    def _default_period(self):
        """ Declarations are usually made for the previous month. """
        return fields.Date.context_today(self) - relativedelta(months=1)

    @api.depends('year', 'month')
    def _compute_dates(self):
        for decl in self:
            if decl.year and decl.month:
                start = date(decl.year, int(decl.month), 1)
                decl.month_number = int(decl.month)
                decl.date_from = start
                decl.date_to = start + relativedelta(months=1, days=-1)
            else:
                decl.month_number = 0
                decl.date_from = decl.date_to = False

    @api.depends('flow', 'year', 'month')
    def _compute_name(self):
        flows = dict(self._fields['flow']._description_selection(self.env))
        for decl in self:
            decl.name = f"{flows.get(decl.flow, '')} {decl.year}-{int(decl.month or 0):02d}"

    @api.depends('line_ids.value', 'line_ids.statistical_value', 'line_ids.net_mass', 'line_ids.move_line_ids',
                 'missing_line_ids')
    def _compute_totals(self):
        for decl in self:
            decl.line_count = len(decl.line_ids)
            decl.move_line_count = len(decl.line_ids.move_line_ids)
            decl.missing_count = len(decl.missing_line_ids)
            decl.total_value = sum(decl.line_ids.mapped('value'))
            decl.total_statistical_value = sum(decl.line_ids.mapped('statistical_value'))
            decl.total_net_mass = sum(decl.line_ids.mapped('net_mass'))

    @api.depends('line_ids', 'line_ids.value', 'line_ids.net_mass', 'line_ids.supplementary_units',
                 'line_ids.partner_vat', 'line_ids.origin_country_id', 'line_ids.transport_mode',
                 'missing_line_ids')
    def _compute_issues(self):
        for decl in self:
            decl.issues = '\n'.join(decl._om_intrastat_issues())

    def _om_intrastat_issues(self):
        """ Messages about data the declaration still misses. Override to add the checks of a member state. """
        self.ensure_one()
        _ = self.env._
        lines = self.line_ids
        issues = []
        if self.missing_line_ids:
            issues.append(_("Invoice lines of goods without a commodity code, not declared: %(count)s",
                            count=len(self.missing_line_ids)))
        checks = [
            (lines.filtered(lambda line: line.currency_id.compare_amounts(line.value, 0) <= 0),
             _("Lines with a value of zero or less (credit notes larger than the invoices): %(count)s")),
            (lines.filtered(lambda line: float_is_zero(line.net_mass, precision_digits=3)
                            and not line.code_id.supplementary_unit),
             _("Lines without net mass (set the Net Mass or the Weight of the products): %(count)s")),
            (lines.filtered(lambda line: line.code_id.supplementary_unit
                            and float_is_zero(line.supplementary_units, precision_digits=3)),
             _("Lines without supplementary units: %(count)s")),
            (lines.filtered(lambda line: not line.origin_country_id),
             _("Lines without country of origin: %(count)s")),
            (lines.filtered(lambda line: not line.transport_mode),
             _("Lines without mode of transport: %(count)s")),
        ]
        if self.flow == 'dispatch':
            checks.append((lines.filtered(lambda line: not line.partner_vat),
                           _("Lines without the VAT number of the customer: %(count)s")))
        for records, message in checks:
            if records:
                issues.append(message % {'count': len(records)})
        return issues

    # ------------------------------------------------------------------
    # Export format registry
    # ------------------------------------------------------------------

    @api.model
    def _om_intrastat_export_formats(self):
        """ Export formats as (key, label). A module adds a format by extending this list and defining
        ``_om_intrastat_export_<key>(self)``, which returns (file name, file content as bytes). """
        xlsx = self.env._("Excel (XLSX)")
        csv_label = self.env._("CSV")
        return [('xlsx', xlsx), ('csv', csv_label)]

    @api.model
    def _selection_export_format(self):
        return self._om_intrastat_export_formats()

    # ------------------------------------------------------------------
    # Computation
    # ------------------------------------------------------------------

    def _om_intrastat_countries(self):
        """ Countries whose trade with the company is declared: the EU member states and Northern Ireland,
        except the country of the company. """
        self.ensure_one()
        countries = self.env.ref('base.europe').country_ids
        countries |= self.env.ref('base.xi', raise_if_not_found=False) or self.env['res.country']
        return countries - self._om_intrastat_company_country()

    def _om_intrastat_excluded_states(self):
        """ Areas of member states outside the EU VAT area (Canary Islands, Ceuta, Melilla...). """
        group = self.env.ref('account.europe_vat', raise_if_not_found=False)
        return group.exclude_state_ids if group else self.env['res.country.state']

    def _om_intrastat_company_country(self):
        self.ensure_one()
        return self.company_id.country_id or self.company_id.account_fiscal_country_id

    def _om_intrastat_companies(self):
        """ The company and its branches that declare under its VAT number. """
        self.ensure_one()
        company = self.company_id
        companies = self.env['res.company'].search([('id', 'child_of', company.id)])
        return companies.filtered(lambda c: c == company or not c.vat or c.vat == company.vat)

    def _om_intrastat_move_types(self):
        """ Invoice types that may give lines of this flow, given the credit note setting of the company. """
        self.ensure_one()
        mode = self.company_id.om_intrastat_credit_note_mode
        if self.flow == 'dispatch':
            types = ['out_invoice']
            if mode == 'negative':
                types.append('out_refund')
            elif mode == 'return':
                types.append('in_refund')
        else:
            types = ['in_invoice']
            if mode == 'negative':
                types.append('in_refund')
            elif mode == 'return':
                types.append('out_refund')
        return types

    def _om_intrastat_move_line_domain(self):
        self.ensure_one()
        return [
            ('company_id', 'in', self._om_intrastat_companies().ids),
            ('parent_state', '=', 'posted'),
            ('date', '>=', self.date_from),
            ('date', '<=', self.date_to),
            ('move_id.move_type', 'in', self._om_intrastat_move_types()),
            ('move_id.om_intrastat_exclude', '=', False),
            ('display_type', '=', 'product'),
            ('product_id', '!=', False),
        ]

    def _om_intrastat_is_goods(self, product):
        """ Only goods are declared, services and combos are not. """
        return product.type == 'consu'

    def _om_intrastat_partner_address(self, move):
        """ The address whose country is the member state of the partner. """
        if move.move_type in SALE_TYPES and move.partner_shipping_id:
            return move.partner_shipping_id
        return move.partner_id

    def _om_intrastat_partner_country(self, move):
        address = self._om_intrastat_partner_address(move)
        if move.om_intrastat_country_id:
            return move.om_intrastat_country_id
        if address.state_id and address.state_id in self._om_intrastat_excluded_states():
            return self.env['res.country']
        return address.country_id or move.commercial_partner_id.country_id

    def _om_intrastat_transaction(self, aml, is_return):
        line_transaction = aml.om_intrastat_transaction_id
        if line_transaction:
            return line_transaction
        if is_return:
            return self.env.ref('om_account_intrastat.transaction_21', raise_if_not_found=False) \
                or self.env['om.intrastat.transaction']
        return (aml.move_id.om_intrastat_transaction_id
                or self.company_id.om_intrastat_transaction_id
                or self.env.ref('om_account_intrastat.transaction_11', raise_if_not_found=False)
                or self.env['om.intrastat.transaction'])

    def _om_intrastat_line_values(self, aml):
        """ Values of a declaration line for one invoice line, or None when the line is not declared.
        Returns (values, missing): missing is True when the line is goods in scope without a commodity code. """
        self.ensure_one()
        move = aml.move_id
        product = aml.product_id
        if not self._om_intrastat_is_goods(product):
            return None, False
        country = self._om_intrastat_partner_country(move)
        if not country or country not in self._om_intrastat_countries():
            return None, False
        code = aml.om_intrastat_code_id or product._om_intrastat_code()
        if not code:
            return None, True
        # a credit note declared as a return goes into the other flow with positive amounts
        is_refund = move.move_type in ('out_refund', 'in_refund')
        is_return = is_refund and self.company_id.om_intrastat_credit_note_mode == 'return'
        value = -aml.balance if move.move_type in SALE_TYPES else aml.balance
        if is_return:
            value = -value
        sign = -1 if is_refund and not is_return else 1
        quantity = aml.quantity
        if aml.product_uom_id and product.uom_id and aml.product_uom_id != product.uom_id:
            quantity = aml.product_uom_id._compute_quantity(quantity, product.uom_id, round=False)
        quantity *= sign
        vals = {
            'country_id': country.id,
            'code_id': code.id,
            'transaction_id': self._om_intrastat_transaction(aml, is_return).id,
            'transport_mode': move.om_intrastat_transport_mode or self.company_id.om_intrastat_transport_mode
            or False,
            'incoterm_id': (move.invoice_incoterm_id or self.company_id.incoterm_id).id,
            'origin_country_id': (aml.om_intrastat_origin_country_id or product.om_intrastat_origin_country_id).id,
            'partner_vat': (self.flow == 'dispatch' and move.commercial_partner_id.vat) or False,
            'region': self.company_id.om_intrastat_region or False,
            'net_mass': quantity * product._om_intrastat_unit_net_mass(),
            'supplementary_units': (quantity * product._om_intrastat_supplementary_factor()
                                    if code.supplementary_unit else 0.0),
            'value': value,
        }
        vals['statistical_value'] = self._om_intrastat_statistical_value(aml, vals)
        return vals, False

    def _om_intrastat_statistical_value(self, aml, vals):
        """ Statistical value of one invoice line: the invoiced value. Override to add the transport and
        insurance costs up to the border, as some member states ask. """
        return vals['value']

    @api.model
    def _om_intrastat_group_fields(self):
        """ Fields that make a declaration line: invoice lines with the same values are added up. """
        return ['country_id', 'code_id', 'transaction_id', 'transport_mode', 'incoterm_id', 'origin_country_id',
                'partner_vat', 'region']

    @api.model
    def _om_intrastat_sum_fields(self):
        return ['net_mass', 'supplementary_units', 'value', 'statistical_value']

    def _om_intrastat_group(self, values_list):
        """ Group the values of the invoice lines into declaration lines (list of create values). """
        group_fields = self._om_intrastat_group_fields()
        sum_fields = self._om_intrastat_sum_fields()
        groups = {}
        for vals, aml in values_list:
            key = tuple(vals.get(f) for f in group_fields)
            group = groups.get(key)
            if group is None:
                group = groups[key] = {f: vals.get(f) for f in group_fields}
                group.update({f: 0.0 for f in sum_fields})
                group['move_line_ids'] = []
            for f in sum_fields:
                group[f] += vals.get(f) or 0.0
            group['move_line_ids'].append(aml.id)
        result = []
        currency = self.currency_id
        for group in groups.values():
            group['value'] = currency.round(group['value'])
            group['statistical_value'] = currency.round(group['statistical_value'])
            group['move_line_ids'] = [Command.set(group['move_line_ids'])]
            group['declaration_id'] = self.id
            result.append(group)
        return result

    def action_compute(self):
        """ (Re)build the lines from the posted invoices and bills of the month. Edited lines are replaced. """
        for decl in self:
            if decl.state != 'draft':
                raise UserError(self.env._("Reset the declaration %(name)s to draft first.", name=decl.name))
            if decl._om_intrastat_company_country() not in (
                    self.env.ref('base.europe').country_ids
                    | (self.env.ref('base.xi', raise_if_not_found=False) or self.env['res.country'])):
                raise UserError(self.env._(
                    "Intrastat is declared by companies in a member state of the European Union. Set the country "
                    "of %(company)s first.", company=decl.company_id.name))
            amls = self.env['account.move.line'].search(decl._om_intrastat_move_line_domain(),
                                                        order='date, move_id, sequence, id')
            values_list = []
            missing = self.env['account.move.line']
            for aml in amls:
                vals, is_missing = decl._om_intrastat_line_values(aml)
                if is_missing:
                    missing |= aml
                elif vals:
                    values_list.append((vals, aml))
            decl.line_ids.unlink()
            self.env['om.intrastat.declaration.line'].create(decl._om_intrastat_group(values_list))
            decl.write({'missing_line_ids': [Command.set(missing.ids)],
                        'computed_on': fields.Datetime.now()})
        return True

    def action_done(self):
        self.write({'state': 'done'})

    def action_draft(self):
        self.write({'state': 'draft'})

    def action_view_missing(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Lines Without Commodity Code"),
            'res_model': 'account.move.line',
            'view_mode': 'list,form',
            'views': [(self.env.ref('om_account_intrastat.view_move_line_intrastat_list').id, 'list'),
                      (False, 'form')],
            'domain': [('id', 'in', self.missing_line_ids.ids)],
            'context': {'create': False},
        }

    def action_view_move_lines(self):
        self.ensure_one()
        return self.line_ids.action_view_move_lines()

    # ------------------------------------------------------------------
    # Export
    # ------------------------------------------------------------------

    def _om_intrastat_round(self, amount):
        """ Whole units (kg, currency, supplementary units), as most member states ask; a mass under one
        kilogram is declared as 1. """
        rounded = float_round(amount, precision_digits=0)
        if not rounded and amount:
            rounded = 1.0 if amount > 0 else -1.0
        return int(rounded)

    @api.model
    def _om_intrastat_country_code(self, country):
        """ Country codes of the declarations: ISO codes, except Greece (EL). """
        if not country:
            return ''
        return 'EL' if country.code == 'GR' else country.code

    def _om_intrastat_export_columns(self):
        """ Columns of the CSV and Excel exports, as (header, function(line) -> value). """
        _ = self.env._
        flows = dict(self._fields['flow']._description_selection(self.env))
        period = f'{self.year}-{int(self.month):02d}'
        country_code = self._om_intrastat_country_code
        rnd = self._om_intrastat_round
        return [
            (_("Period"), lambda line: period),
            (_("Flow"), lambda line: flows[self.flow]),
            (_("Commodity Code"), lambda line: line.code_id.code),
            (_("Partner Country"), lambda line: country_code(line.country_id)),
            (_("Country of Origin"), lambda line: country_code(line.origin_country_id)),
            (_("Nature of Transaction"), lambda line: line.transaction_id.code or ''),
            (_("Mode of Transport"), lambda line: line.transport_mode or ''),
            (_("Delivery Terms"), lambda line: line.incoterm_id.code or ''),
            (_("Region"), lambda line: line.region or ''),
            (_("Partner VAT"), lambda line: line.partner_vat or ''),
            (_("Net Mass (kg)"), lambda line: rnd(line.net_mass)),
            (_("Supplementary Units"),
             lambda line: rnd(line.supplementary_units) if line.code_id.supplementary_unit else ''),
            (_("Supplementary Unit"), lambda line: line.code_id.supplementary_unit or ''),
            (_("Invoiced Value"), lambda line: rnd(line.value)),
            (_("Statistical Value"), lambda line: rnd(line.statistical_value)),
        ]

    def _om_intrastat_export_table(self):
        self.ensure_one()
        columns = self._om_intrastat_export_columns()
        rows = [[getter(line) for _header, getter in columns] for line in self.line_ids]
        return [header for header, _getter in columns], rows

    def _om_intrastat_export_filename(self, extension):
        self.ensure_one()
        return f'intrastat_{self.flow}_{self.year}_{int(self.month):02d}.{extension}'

    def _om_intrastat_export_csv(self):
        headers, rows = self._om_intrastat_export_table()
        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=';', lineterminator='\r\n')
        writer.writerow(headers)
        writer.writerows(rows)
        return self._om_intrastat_export_filename('csv'), buffer.getvalue().encode('utf-8')

    def _om_intrastat_export_xlsx(self):
        headers, rows = self._om_intrastat_export_table()
        buffer = io.BytesIO()
        workbook = xlsxwriter.Workbook(buffer, {'in_memory': True})
        sheet = workbook.add_worksheet(self.env._("Intrastat"))
        bold = workbook.add_format({'bold': True, 'bg_color': '#EDE7F0', 'border': 1})
        for col, header in enumerate(headers):
            sheet.write(0, col, header, bold)
            width = max([len(str(header))] + [len(str(row[col])) for row in rows])
            sheet.set_column(col, col, min(max(width + 2, 8), 40))
        for row_index, row in enumerate(rows, start=1):
            for col, value in enumerate(row):
                sheet.write(row_index, col, value)
        sheet.freeze_panes(1, 0)
        workbook.close()
        return self._om_intrastat_export_filename('xlsx'), buffer.getvalue()

    def _om_intrastat_check_export(self):
        """ Raise when the declaration cannot be exported. Override for the rules of a member state. """
        self.ensure_one()
        if not self.line_ids:
            raise UserError(self.env._("The declaration %(name)s has no lines: compute it first.", name=self.name))

    def action_export(self):
        self.ensure_one()
        formats = dict(self._om_intrastat_export_formats())
        if self.export_format not in formats:
            raise UserError(self.env._("Unknown export format %(format)s.", format=self.export_format))
        self._om_intrastat_check_export()
        filename, content = getattr(self, f'_om_intrastat_export_{self.export_format}')()
        attachment = self.env['ir.attachment'].create({
            'name': filename,
            'raw': content,
            'res_model': self._name,
            'res_id': self.id,
        })
        self.message_post(
            body=self.env._("Exported as %(format)s.", format=formats[self.export_format]),
            attachment_ids=attachment.ids)
        return {
            'type': 'ir.actions.act_url',
            'url': f'/web/content/{attachment.id}?download=true',
            'target': 'download',
        }


class OmIntrastatDeclarationLine(models.Model):
    _name = 'om.intrastat.declaration.line'
    _description = 'Intrastat Declaration Line'
    _order = 'country_id, code_id, id'

    declaration_id = fields.Many2one('om.intrastat.declaration', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='declaration_id.company_id', store=True)
    currency_id = fields.Many2one(related='declaration_id.currency_id')
    flow = fields.Selection(related='declaration_id.flow')
    state = fields.Selection(related='declaration_id.state')
    country_id = fields.Many2one('res.country', string='Partner Country', required=True)
    code_id = fields.Many2one('om.intrastat.code', string='Commodity Code', required=True)
    supplementary_unit = fields.Char(related='code_id.supplementary_unit')
    transaction_id = fields.Many2one('om.intrastat.transaction', string='Nature of Transaction')
    transport_mode = fields.Selection(TRANSPORT_MODES, string='Mode of Transport')
    incoterm_id = fields.Many2one('account.incoterms', string='Delivery Terms')
    origin_country_id = fields.Many2one('res.country', string='Country of Origin')
    partner_vat = fields.Char(string='Partner VAT')
    region = fields.Char()
    net_mass = fields.Float(string='Net Mass (kg)', digits='Stock Weight')
    supplementary_units = fields.Float(digits='Product Unit')
    value = fields.Monetary(string='Invoiced Value')
    statistical_value = fields.Monetary()
    move_line_ids = fields.Many2many(
        'account.move.line', 'om_intrastat_declaration_line_aml_rel', 'line_id', 'move_line_id',
        string='Invoice Lines', readonly=True)
    move_line_count = fields.Integer(compute='_compute_move_line_count', string='Invoice Lines Count')

    @api.depends('move_line_ids')
    def _compute_move_line_count(self):
        for line in self:
            line.move_line_count = len(line.move_line_ids)

    def _check_draft(self):
        if any(line.declaration_id.state == 'done' for line in self):
            raise UserError(self.env._("A declaration that is done cannot be changed: reset it to draft first."))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._check_draft()
        return lines

    def write(self, vals):
        self._check_draft()
        return super().write(vals)

    def unlink(self):
        self._check_draft()
        return super().unlink()

    def action_view_move_lines(self):
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Invoice Lines"),
            'res_model': 'account.move.line',
            'view_mode': 'list,form',
            'views': [(self.env.ref('om_account_intrastat.view_move_line_intrastat_list').id, 'list'),
                      (False, 'form')],
            'domain': [('id', 'in', self.move_line_ids.ids)],
            'context': {'create': False},
        }
