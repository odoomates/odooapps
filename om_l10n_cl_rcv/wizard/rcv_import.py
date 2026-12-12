"""Import of a CSV file of the Registro de Compras y Ventas as downloaded from the SII site ("Descargar Detalles").

The SII gives one file per register and, for the purchases, per state (file names with REGISTRO, PENDIENTE,
RECLAMADO, NO_INCLUIR); the columns are separated by semicolons. The columns are found by their names (accents, case
and dots ignored), so their order does not matter. The names read (UNCONFIRMED: from files seen in practice, no
published SII specification was found; a missing optional column counts as empty):

* purchases: Tipo Doc, Tipo Compra, RUT Proveedor, Razon Social, Folio, Fecha Docto, Fecha Recepcion, Fecha Acuse,
  Monto Exento, Monto Neto, Monto IVA Recuperable, Monto Iva No Recuperable, Monto Total, Monto Neto Activo Fijo,
  IVA Activo Fijo, IVA uso Comun;
* sales: Tipo Doc, Tipo Venta, Rut cliente, Razon Social, Folio, Fecha Docto, Fecha Recepcion, Fecha Acuse Recibo,
  Monto Exento, Monto Neto, Monto IVA, Monto total; the boleta lines (types 35, 38, 39, 41, 48) are monthly summaries,
  with their number of documents in "Total Documentos" when the file has it.
"""
import csv
import unicodedata
from datetime import datetime, timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..models.rcv_line import SUMMARY_TYPES, normalize_folio, normalize_vat

COLUMNS = {
    'document_type_code': ['tipo doc', 'tipo docto', 'tipo documento'],
    'purchase_kind': ['tipo compra'],
    'partner_vat': ['rut proveedor', 'rut cliente', 'rut emisor', 'rut receptor'],
    'partner_name': ['razon social'],
    'folio': ['folio'],
    'issue_date': ['fecha docto', 'fecha documento', 'fecha emision'],
    'reception_date': ['fecha recepcion'],
    'ack_date': ['fecha acuse', 'fecha acuse recibo'],
    'exempt_amount': ['monto exento'],
    'net_amount': ['monto neto'],
    'vat_amount': ['monto iva recuperable', 'monto iva'],
    'non_recoverable_vat': ['monto iva no recuperable'],
    'total_amount': ['monto total'],
    'fixed_asset_net': ['monto neto activo fijo'],
    'fixed_asset_vat': ['iva activo fijo'],
    'common_use_vat': ['iva uso comun'],
    'document_count': ['total documentos', 'cantidad documentos'],
}
REQUIRED = ('document_type_code', 'folio', 'total_amount')
STATE_MARKS = [('PENDIENTE', 'pending'), ('RECLAMADO', 'claimed'), ('NO_INCLUIR', 'not_included'),
               ('REGISTRO', 'registered')]


def simplify(text):
    """'Monto IVA Recuperable ' -> 'monto iva recuperable'; 'Fecha Recepción' -> 'fecha recepcion'."""
    text = unicodedata.normalize('NFKD', text or '').encode('ascii', 'ignore').decode()
    text = text.replace('.', ' ').replace('_', ' ').lower()
    return ' '.join(text.split())


def to_amount(text):
    """'1.234.567' or '1234567' or '-1234' -> float (the SII files carry pesos without decimals)."""
    text = (text or '').strip().replace(' ', '')
    if not text:
        return 0.0
    if ',' in text:
        text = text.replace('.', '').replace(',', '.')
    elif text.count('.') >= 1 and len(text.rsplit('.', 1)[1]) == 3:
        text = text.replace('.', '')
    try:
        return float(text)
    except ValueError:
        return 0.0


def to_date(text):
    text = (text or '').strip()
    for pattern in ('%d/%m/%Y %H:%M:%S', '%d/%m/%Y %H:%M', '%d/%m/%Y', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d', '%d-%m-%Y'):
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    return False


def purchase_type_of(row):
    """The purchase type of a purchase row: the text of Tipo Compra, else the VAT columns."""
    kind = simplify(row.get('purchase_kind', ''))
    if 'supermercado' in kind:
        return 'supermarket'
    if 'activo fijo' in kind:
        return 'fixed_asset'
    if 'uso comun' in kind:
        return 'common_use'
    if 'no recup' in kind:
        return 'not_recoverable'
    if to_amount(row.get('common_use_vat')):
        return 'common_use'
    if to_amount(row.get('fixed_asset_vat')) or to_amount(row.get('fixed_asset_net')):
        return 'fixed_asset'
    if to_amount(row.get('non_recoverable_vat')) and not to_amount(row.get('vat_amount')):
        return 'not_recoverable'
    return 'business'


def read_rows(content):
    """[{column key: text}] of the file; raises ValueError when a required column is missing."""
    for encoding in ('utf-8-sig', 'cp1252', 'latin-1'):
        try:
            text = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        raise ValueError('empty')
    delimiter = ';' if lines[0].count(';') >= lines[0].count(',') else ','
    reader = csv.reader(lines, delimiter=delimiter)
    header = [simplify(name) for name in next(reader)]
    positions = {}
    for key, names in COLUMNS.items():
        for name in names:
            if name in header:
                positions[key] = header.index(name)
                break
    missing = [key for key in REQUIRED if key not in positions]
    if missing:
        raise ValueError(', '.join(COLUMNS[key][0] for key in missing))
    rows = []
    for cells in reader:
        if not any(cell.strip() for cell in cells):
            continue
        rows.append({key: cells[index].strip() if index < len(cells) else '' for key, index in positions.items()})
    return rows


class OmL10nClRcvImport(models.TransientModel):
    _name = 'om.l10n.cl.rcv.import'
    _description = 'Chile RCV Import'

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company,
                                 domain=lambda self: [('id', 'in', self.env.companies.ids)])
    kind = fields.Selection([('purchase', 'Purchases'), ('sale', 'Sales')], string='Register', required=True,
                            default='purchase')
    period = fields.Date(required=True,
                         default=lambda self: (fields.Date.context_today(self).replace(day=1)
                                               - timedelta(days=1)).replace(day=1),
                         help="Any day of the month of the register.")
    sii_state = fields.Selection([('registered', 'Registered'), ('pending', 'Pending'), ('claimed', 'Claimed'),
                                  ('not_included', 'Not Included')], string='SII Status', default='registered',
                                 help="The state of the purchases of the file (the SII gives one file per state).")
    data_file = fields.Binary(string='File', required=True)
    filename = fields.Char()

    @api.onchange('filename')
    def _onchange_filename(self):
        name = (self.filename or '').upper()
        if 'VENTA' in name:
            self.kind = 'sale'
        elif 'COMPRA' in name:
            self.kind = 'purchase'
        for mark, state in STATE_MARKS:
            if mark in name:
                self.sii_state = state
                break

    def _om_cl_values(self, row):
        self.ensure_one()
        company = self.company_id
        code = (row.get('document_type_code') or '').strip()
        sale = self.kind == 'sale'
        partner_vat = row.get('partner_vat') or ''
        summary = sale and code in SUMMARY_TYPES
        values = {
            'company_id': company.id, 'kind': self.kind, 'period': self.period.replace(day=1),
            'sii_state': False if sale else self.sii_state,
            'document_type_code': code, 'folio': row.get('folio') or '',
            'issuer_vat': company.vat if sale else partner_vat,
            'receiver_vat': partner_vat if sale else company.vat,
            'partner_name': row.get('partner_name') or '',
            'issue_date': to_date(row.get('issue_date')), 'reception_date': to_date(row.get('reception_date')),
            'ack_date': to_date(row.get('ack_date')),
            'net_amount': to_amount(row.get('net_amount')), 'exempt_amount': to_amount(row.get('exempt_amount')),
            'vat_amount': to_amount(row.get('vat_amount')),
            'non_recoverable_vat': to_amount(row.get('non_recoverable_vat')),
            'common_use_vat': to_amount(row.get('common_use_vat')),
            'fixed_asset_vat': to_amount(row.get('fixed_asset_vat')),
            'total_amount': to_amount(row.get('total_amount')),
            'is_summary': summary,
            'document_count': int(to_amount(row.get('document_count'))) or 1,
            'purchase_type': False if sale else purchase_type_of(row),
        }
        if partner_vat and not summary:
            number = normalize_vat(partner_vat)
            partner = self.env['res.partner'].search([('vat', 'ilike', number[-4:-1] or number)]).filtered(
                lambda partner: normalize_vat(partner.vat) == number).commercial_partner_id[:1]
            values['partner_id'] = partner.id
        return values

    def action_import(self):
        self.ensure_one()
        try:
            raw = self.data_file
            rows = read_rows(bytes(getattr(raw, 'content', raw) or b''))
        except ValueError as error:
            raise UserError(self.env._(
                "This file is not a register of the SII as downloaded (columns missing: %(columns)s).",
                columns=str(error))) from None
        if not rows:
            raise UserError(self.env._("The file has no document."))
        Line = self.env['om.l10n.cl.rcv.line']
        period = self.period.replace(day=1)
        existing = {}
        for line in Line.search([('company_id', '=', self.company_id.id), ('kind', '=', self.kind),
                                 ('period', '=', period), ('match_state', '!=', 'books_only')]):
            existing[line._om_cl_key() + (line.is_summary,)] = line
        vals_list = []
        for row in rows:
            values = self._om_cl_values(row)
            key = (normalize_vat(values['issuer_vat']), values['document_type_code'],
                   normalize_folio(values['folio']), values['is_summary'])
            line = existing.get(key)
            if line:
                # the same document imported again (or from the file of another state): updated, not doubled
                line.write(values)
            else:
                vals_list.append(values)
        lines = Line.create(vals_list)
        Line._om_cl_reconcile(self.company_id, period, self.kind)
        action = self.env['ir.actions.act_window']._for_xml_id('om_l10n_cl_rcv.action_rcv_line')
        action['domain'] = [('company_id', '=', self.company_id.id), ('kind', '=', self.kind),
                            ('period', '=', period)]
        action['context'] = {'om_cl_imported': len(lines)}
        return action
