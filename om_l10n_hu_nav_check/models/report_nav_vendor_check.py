from odoo import api, models
from odoo.tools.translate import LazyTranslate

from .nav_invoice import invoice_key, tax_number

_lt = LazyTranslate(__name__)

# the groups of the report, in its order
GROUPS = ('missing', 'difference', 'reference', 'duplicate', 'not_at_nav', 'draft', 'matched')


class OmL10nHuNavVendorCheck(models.AbstractModel):
    """The invoices NAV holds for the company next to the vendor bills of the books: missing in Odoo, with another
    amount or another number, entered twice, not at NAV, still in draft, or the same. Read only: NAV is asked by the
    assistant Ask NAV, never by the report, and no bill is made or changed."""
    _name = 'om.l10n.hu.nav.vendor.check'
    _inherit = 'om.dynamic.report'
    _description = 'NAV Vendor Invoice Check'

    _report_name = 'NAV Vendor Invoice Check'
    _report_description = _lt("Invoices NAV holds for the company against the vendor bills.")
    _report_sequence = 73
    _report_icon = 'rule'
    _report_section = 'hungary'
    _report_rounding = False

    @api.model
    def _om_report_title(self):
        return self.env._("NAV Vendor Invoice Check")

    @api.model
    def _om_sections(self):
        return {**super()._om_sections(), 'hungary': self.env._("Hungary")}

    @api.model
    def _fx_companies(self):
        return super()._fx_companies().filtered(lambda company: company.account_fiscal_country_id.code == 'HU')

    @api.model
    def _hu_incomplete(self, options):
        return self.env['om.l10n.hu.nav.query']._hu_missing_days(
            self.env['res.company'].browse(self._odr_company_ids()), options['date_from'], options['date_to'])

    @api.model
    def _om_notice(self, options):
        if not self._fx_companies():
            return self.env._("Choose a Hungarian company in the company switcher.")
        if self._hu_incomplete(options):
            return self.env._(
                "NAV was not asked for every day of this period: use Ask NAV for Vendor Invoices in the same menu. "
                "Until then the bills that are not at NAV are not shown.")
        return ''

    @api.model
    def _om_toggles(self):
        return [{'key': 'to_do', 'label': self.env._("Only what is left to do"), 'default': True,
                 'help': self.env._("The bills that are the same at NAV are hidden.")}]

    @api.model
    def _om_choices(self):
        return []

    @api.model
    def _om_name_label(self, options):
        return self.env._("Invoice Number")

    @api.model
    def _om_get_columns(self, options):
        return [
            {'key': 'date', 'label': self.env._("Invoice Date"), 'type': 'date'},
            {'key': 'partner', 'label': self.env._("Vendor"), 'type': 'char'},
            {'key': 'vat', 'label': self.env._("Tax Number"), 'type': 'char'},
            {'key': 'bill', 'label': self.env._("Vendor Bill"), 'type': 'char'},
            {'key': 'note', 'label': self.env._("Note"), 'type': 'char'},
            {'key': 'nav', 'label': self.env._("Gross at NAV (HUF)"), 'type': 'monetary', 'blank_zero': True},
            {'key': 'books', 'label': self.env._("Gross in the Books (HUF)"), 'type': 'monetary', 'blank_zero': True},
            {'key': 'difference', 'label': self.env._("Difference"), 'type': 'monetary', 'blank_zero': True},
        ]

    @api.model
    def _hu_group_label(self, key):
        return {
            'missing': self.env._("At NAV, no bill in Odoo"),
            'difference': self.env._("Another amount"),
            'reference': self.env._("Another invoice number"),
            'duplicate': self.env._("Entered more than once"),
            'not_at_nav': self.env._("In the books, not at NAV"),
            'draft': self.env._("Bill still in draft"),
            'matched': self.env._("The same"),
        }[key]

    # ------------------------------------------------------------------
    # Match
    # ------------------------------------------------------------------

    @api.model
    def _hu_partner_vats(self, partner):
        partner = partner.commercial_partner_id
        return {number for number in (tax_number(partner.vat), tax_number(partner.l10n_hu_group_vat)) if number}

    @api.model
    def _hu_bills(self, options, invoices):
        """The vendor bills of the period, and those that can be one of ``invoices`` whatever their date."""
        Move = self.env['account.move']
        domain = [('company_id', 'in', self._odr_company_ids()), ('move_type', 'in', Move.get_purchase_types()),
                  ('state', '!=', 'cancel')]
        period = Move.search([*domain, ('invoice_date', '>=', options['date_from']),
                              ('invoice_date', '<=', options['date_to'])], order='invoice_date, id')
        vats = {vat for invoice in invoices for vat in (invoice.supplier_vat, invoice.supplier_member_vat) if vat}
        partners = self.env['res.partner'].with_context(active_test=False).search(
            ['|', ('vat', '!=', False), ('l10n_hu_group_vat', '!=', False)]).filtered(
                lambda partner: self._hu_partner_vats(partner) & vats) if vats else self.env['res.partner']
        return period, period | Move.search(
            [*domain, ('commercial_partner_id', 'in', partners.commercial_partner_id.ids)], order='invoice_date, id')

    @api.model
    def _hu_books(self, move):
        """The gross amount of a bill in HUF, positive for a bill and negative for a refund."""
        return -self.env['om.l10n.hu.nav.check']._hu_gross(move)

    @api.model
    def _hu_same_amount(self, invoice, move):
        """Compared in the currency of the invoice, as the rate of the books may be another one; to the forint, as NAV
        keeps decimals that are not paid."""
        if not invoice.has_amount:
            return True
        huf = invoice.currency_huf_id
        if move.currency_id == invoice.currency_id:
            tolerance = 1.0 if move.currency_id == huf else 0.011
            return abs(invoice.amount_total + move.amount_total_in_currency_signed) < tolerance
        return abs(invoice.amount_total_huf - self._hu_books(move)) < 1.0

    @api.model
    def _hu_match(self, options):
        """[(group, invoice of NAV, vendor bill)] of the period."""
        Invoice = self.env['om.l10n.hu.nav.invoice'].sudo()
        companies = [('company_id', 'in', self._odr_company_ids())]
        invoices = Invoice.search([*companies, ('issue_date', '>=', options['date_from']),
                                   ('issue_date', '<=', options['date_to'])], order='issue_date, id')
        period, bills = self._hu_bills(options, invoices)
        by_key = {}
        for move in bills:
            for vat in self._hu_partner_vats(move.partner_id):
                key = (move.company_id, vat, invoice_key(move.ref))
                by_key[key] = by_key.get(key, self.env['account.move']) | move
        rows, taken, left = [], set(), []
        for invoice in invoices:
            found = self.env['account.move'].union(
                by_key.get((invoice.company_id, *key), self.env['account.move']) for key in invoice._hu_keys())
            found = found.filtered(lambda move: move.id not in taken)
            if not found:
                left.append(invoice)
                continue
            # of several, the posted one with the amount of NAV is the invoice
            found = found.sorted(lambda move: (move.state != 'posted', not self._hu_same_amount(invoice, move),
                                               move.id))
            taken.update(found.ids)
            move = found[0]
            group = 'matched' if self._hu_same_amount(invoice, move) else 'difference'
            rows.append(('draft' if move.state == 'draft' else group, invoice, move))
            rows += [('duplicate', Invoice, other) for other in found[1:]]
        # the bills of the period whose invoice NAV dates outside of it
        vats = {vat for move in period for vat in self._hu_partner_vats(move.partner_id)}
        elsewhere = {
            (invoice.company_id, *key) for invoice in Invoice.search([
                *companies, '|', ('supplier_vat', 'in', list(vats)), ('supplier_member_vat', 'in', list(vats))])
            for key in invoice._hu_keys()}
        open_bills = [
            move for move in period if move.id not in taken and (numbers := self._hu_partner_vats(move.partner_id))
            and not any((move.company_id, vat, invoice_key(move.ref)) in elsewhere for vat in numbers)]
        # the same vendor, day and amount, one of each: the number was typed another way
        for invoice in left:
            def alike(move, invoice=invoice):
                return (move.company_id == invoice.company_id and move.invoice_date == invoice.issue_date
                        and {invoice.supplier_vat, invoice.supplier_member_vat} & self._hu_partner_vats(move.partner_id)
                        and invoice.has_amount and self._hu_same_amount(invoice, move))
            same = [move for move in open_bills if alike(move)]
            if len(same) == 1 and sum(alike(same[0], other) for other in left) == 1:
                open_bills.remove(same[0])
                rows.append(('reference', invoice, same[0]))
            else:
                rows.append(('missing', invoice, self.env['account.move']))
        if not self._hu_incomplete(options):
            rows += [('not_at_nav', Invoice, move) for move in open_bills if move.state == 'posted']
        return rows

    @api.model
    def _hu_row(self, group, invoice, move):
        nav = invoice.amount_total_huf if invoice.has_amount else 0.0
        books = self._hu_books(move) if move else 0.0
        notes = []
        if invoice and not invoice.has_amount:
            notes.append(self.env._("NAV gives no amount"))
        if invoice.original_number:
            notes.append(self.env._("Changes %(number)s", number=invoice.original_number))
        if group == 'reference':
            notes.append(self.env._("The bill has %(number)s", number=move.ref or self.env._("no number")))
        if move and invoice and move.invoice_date != invoice.issue_date:
            notes.append(self.env._("The bill is of %(date)s", date=self._om_format_date(move.invoice_date))
                         if move.invoice_date else self.env._("The bill has no date"))
        return {
            'date': str(invoice.issue_date or move.invoice_date or ''),
            'partner': invoice.supplier_name or move.commercial_partner_id.name or '',
            'vat': invoice.supplier_vat or move.commercial_partner_id.vat or '',
            'bill': (move.name if move.name and move.name != '/' else self.env._("Draft")) if move else '',
            'note': ' - '.join(notes), 'nav': nav, 'books': books,
            'difference': books - nav if move and invoice.has_amount else 0.0}

    # ------------------------------------------------------------------
    # Report
    # ------------------------------------------------------------------

    @api.model
    def _om_compute(self, options):
        groups = {key: [] for key in GROUPS}
        for group, invoice, move in self._hu_match(options):
            if not (options.get('to_do') and group == 'matched'):
                groups[group].append((invoice, move, self._hu_row(group, invoice, move)))
        keys = ('nav', 'books', 'difference')
        tree, total = [], dict.fromkeys(keys, 0.0)
        for group, found in groups.items():
            if not found:
                continue
            values = {key: sum(row[key] for _invoice, _move, row in found) for key in keys}
            for key in keys:
                total[key] += values[key]
            line_id = 'group-%s' % group
            children = []
            for invoice, move, row in found:
                child_id = '%s|%s' % (line_id, 'move-%s' % move.id if move else 'nav-%s' % invoice.id)
                name = invoice.name or move.ref or '/'
                children.append(self._odr_node(child_id, name, self._om_line(
                    child_id, name, row, parent_id=line_id, level=1, kind='detail',
                    open_record=('account.move', move.id) if move else ('om.l10n.hu.nav.invoice', invoice.id))))
            name = self._hu_group_label(group)
            tree.append(self._odr_node(line_id, name, self._om_line(
                line_id, name, values, kind='leaf', has_children=True, count=len(children), drill=True,
                drill_label=self.env._("Invoices")), children))
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {'tree': tree, 'total': total if tree else False, 'records': {
            group: ('om.l10n.hu.nav.invoice', [invoice.id for invoice, _move, _row in found]) if group == 'missing'
            else ('account.move', [move.id for _invoice, move, _row in found]) for group, found in groups.items()}}

    @api.model
    def _odr_detail_lines(self, data, options, line, offset, limit):
        return [], 0

    @api.model
    def _om_line_action(self, options, line_id):
        group = (line_id or '').removeprefix('group-')
        model, ids = self._om_compute_cached(options)['records'].get(group) or (False, [])
        if not ids:
            return False
        view = self.env.ref('account.view_in_invoice_tree').id if model == 'account.move' else False
        return {
            'type': 'ir.actions.act_window',
            'name': self._hu_group_label(group),
            'res_model': model,
            'view_mode': 'list,form',
            'views': [(view, 'list'), (False, 'form')],
            'domain': [('id', 'in', ids)],
            'context': {'create': False},
        }

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._(
            "Invoices of the NAV Online Invoice by invoice date, as they were when NAV was asked. Amounts in HUF.")}
