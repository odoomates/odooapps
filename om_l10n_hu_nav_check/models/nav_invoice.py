import re
from datetime import timedelta

import dateutil.parser
from lxml import etree

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import cleanup_xml_node

from odoo.addons.l10n_hu_edi.models.l10n_hu_edi_connection import L10nHuEdiConnection, L10nHuEdiConnectionError

# NAV answers for 35 days at most in one question
MAX_DAYS = 35


def tax_number(value):
    """The first 8 digits of a Hungarian tax number, '' for anything else: 12345678-2-41, 12345678 or HU12345678."""
    match = re.fullmatch(r'(?:HU)?(\d{8})(?:-?\d-?\d{2})?', re.sub(r'\s', '', value or '').upper())
    return match.group(1) if match else ''


def invoice_key(value):
    """An invoice number without spaces and in capitals, to compare what was typed with what NAV has."""
    return re.sub(r'\s', '', value or '').upper()


class OmL10nHuNavQuery(models.Model):
    _name = 'om.l10n.hu.nav.query'
    _description = 'Question to NAV about Vendor Invoices'
    _order = 'id desc'

    company_id = fields.Many2one('res.company', required=True, readonly=True, ondelete='cascade', index=True)
    date_from = fields.Date(string='From', required=True, readonly=True)
    date_to = fields.Date(string='To', required=True, readonly=True)
    invoice_count = fields.Integer(string='Invoices', readonly=True)

    @api.model
    def _hu_missing_days(self, companies, date_from, date_to):
        """Whether a day of the period was asked to NAV for none of its questions, for one of the companies. A day
        counts once it was over when NAV was asked."""
        for company in companies:
            day = fields.Date.to_date(date_from)
            end = min(fields.Date.to_date(date_to), fields.Date.context_today(self))
            for query in self.sudo().search([('company_id', '=', company.id)], order='date_from'):
                if query.date_from <= day:
                    day = max(day, query.date_to + timedelta(days=1))
            if day <= end:
                return True
        return False


class OmL10nHuNavInvoice(models.Model):
    """An invoice made out to the company, as the NAV Online Invoice lists it. Only NAV fills it in."""
    _name = 'om.l10n.hu.nav.invoice'
    _description = 'Vendor Invoice at NAV'
    _order = 'issue_date desc, id desc'

    name = fields.Char(string='Invoice Number', required=True, readonly=True, index=True)
    company_id = fields.Many2one('res.company', required=True, readonly=True, ondelete='cascade', index=True)
    batch_index = fields.Integer(readonly=True)
    operation = fields.Selection(
        [('CREATE', 'Invoice'), ('MODIFY', 'Modification'), ('STORNO', 'Cancellation')], string='Type', readonly=True)
    original_number = fields.Char(string='Original Invoice', readonly=True)
    supplier_name = fields.Char(string='Vendor', readonly=True)
    supplier_vat = fields.Char(string='Tax Number', readonly=True)
    supplier_member_vat = fields.Char(string='Group Member Tax Number', readonly=True)
    issue_date = fields.Date(string='Invoice Date', readonly=True, index=True)
    delivery_date = fields.Date(readonly=True)
    currency_id = fields.Many2one('res.currency', readonly=True)
    currency_huf_id = fields.Many2one('res.currency', compute='_compute_currency_huf_id')
    has_amount = fields.Boolean(readonly=True, help="NAV does not give the amounts of every invoice.")
    amount_total = fields.Monetary(string='Gross', readonly=True)
    amount_tax_huf = fields.Monetary(string='VAT (HUF)', currency_field='currency_huf_id', readonly=True)
    amount_total_huf = fields.Monetary(string='Gross (HUF)', currency_field='currency_huf_id', readonly=True)
    sent_on = fields.Datetime(string='Received by NAV', readonly=True)
    transaction_code = fields.Char(readonly=True)
    transaction_index = fields.Integer(readonly=True)

    _nav_unique = models.Constraint(
        'unique (company_id, transaction_code, transaction_index, batch_index)',
        'This invoice of NAV is already there.')

    def _compute_currency_huf_id(self):
        self.currency_huf_id = self.env.ref('base.HUF')

    def _hu_keys(self):
        """{(tax number, invoice number)} a vendor bill can have for this invoice. The bills Odoo fetches from NAV
        carry the index of the batch after the number."""
        self.ensure_one()
        numbers = {self.name}
        if self.batch_index:
            numbers.add(f'{self.name}-{self.batch_index}')
        return {(vat, invoice_key(number)) for vat in (self.supplier_vat, self.supplier_member_vat) if vat
                for number in numbers}

    # ------------------------------------------------------------------
    # Ask NAV
    # ------------------------------------------------------------------

    @api.model
    def _hu_fetch(self, company, date_from, date_to):
        """Ask NAV for the invoices made out to ``company`` with an invoice date of the period. All or nothing: an
        error in between leaves what was there. Returns their number."""
        company.ensure_one()
        if company.l10n_hu_edi_server_mode not in ('test', 'production'):
            raise UserError(self.env._(
                "Set the NAV credentials of %(company)s first, in the Accounting settings, in production or test mode.",
                company=company.name))
        credentials = company.sudo()._l10n_hu_edi_get_credentials_dict()
        digests = []
        try:
            with L10nHuEdiConnection(self.env) as connection:
                start = date_from
                while start <= date_to:
                    end = min(start + timedelta(days=MAX_DAYS - 1), date_to)
                    digests += self._hu_ask(connection, credentials, start, end)
                    start = end + timedelta(days=1)
        except L10nHuEdiConnectionError as error:
            raise UserError(self.env._("NAV did not give the vendor invoices: %(error)s", error=error)) from error
        self._hu_store(company, digests)
        self.env['om.l10n.hu.nav.query'].sudo().create({
            'company_id': company.id, 'date_from': date_from, 'date_to': date_to, 'invoice_count': len(digests)})
        return len(digests)

    @api.model
    def _hu_ask(self, connection, credentials, date_from, date_to):
        digests, page, pages = [], 1, 1
        while page <= pages:
            request = self.env['ir.qweb']._render('om_l10n_hu_nav_check.vendor_invoice_request', {
                **connection._get_header_values(credentials), 'page': page,
                'date_from': str(date_from), 'date_to': str(date_to)})
            request = etree.tostring(cleanup_xml_node(request, remove_blank_nodes=False), xml_declaration=True,
                                     encoding='UTF-8')
            answer = connection._call_nav_endpoint(credentials['mode'], 'queryInvoiceDigest', request,
                                                   timeout=(20, 60))
            connection._parse_error_response(answer)
            result = answer.find('{*}invoiceDigestResult')
            if result is None:
                raise L10nHuEdiConnectionError(self.env._("The answer has no list of invoices."))
            pages = int(result.findtext('{*}availablePage') or 0)
            digests += [self._hu_digest_values(digest) for digest in result.iterfind('{*}invoiceDigest')]
            page += 1
        return digests

    @api.model
    def _hu_digest_values(self, digest):
        def text(name):
            return digest.findtext('{*}%s' % name) or False

        def total(suffix=''):
            return float(text('invoiceNetAmount' + suffix) or 0) + float(text('invoiceVatAmount' + suffix) or 0)

        sent = text('insDate')
        return {
            'name': text('invoiceNumber'), 'batch_index': int(text('batchIndex') or 0),
            'operation': text('invoiceOperation'), 'original_number': text('originalInvoiceNumber'),
            'supplier_name': text('supplierName'), 'supplier_vat': tax_number(text('supplierTaxNumber')),
            'supplier_member_vat': tax_number(text('supplierGroupMemberTaxNumber')),
            'issue_date': text('invoiceIssueDate'), 'delivery_date': text('invoiceDeliveryDate'),
            'currency_id': self.env['res.currency'].with_context(active_test=False).search(
                [('name', '=', text('currency') or 'HUF')], limit=1).id,
            # a simplified invoice may come without its VAT: its total is not known
            'has_amount': bool(text('invoiceNetAmountHUF') and text('invoiceVatAmountHUF')),
            'amount_total': total(), 'amount_total_huf': total('HUF'),
            'amount_tax_huf': float(text('invoiceVatAmountHUF') or 0),
            'sent_on': sent and fields.Datetime.to_string(dateutil.parser.isoparse(sent).replace(tzinfo=None)),
            'transaction_code': text('transactionId') or '', 'transaction_index': int(text('index') or 0),
        }

    @api.model
    def _hu_store(self, company, digests):
        known = {
            (invoice.transaction_code, invoice.transaction_index, invoice.batch_index): invoice
            for invoice in self.sudo().search([
                ('company_id', '=', company.id), ('transaction_code', 'in', [d['transaction_code'] for d in digests])])}
        to_create = {}
        for values in digests:
            key = (values['transaction_code'], values['transaction_index'], values['batch_index'])
            if key in known:
                known[key].write(values)
            else:
                to_create[key] = {**values, 'company_id': company.id}
        self.sudo().create(list(to_create.values()))
