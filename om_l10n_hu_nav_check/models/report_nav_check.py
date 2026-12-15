from lxml import etree

from odoo import api, models
from odoo.tools import html2plaintext
from odoo.tools.translate import LazyTranslate

_lt = LazyTranslate(__name__)

# the status of the NAV Online Invoice of l10n_hu_edi -> the group of the report, in its order
GROUPS = ('not_sent', 'rejected', 'timeout', 'warning', 'waiting', 'cancelled', 'confirmed')
STATE_GROUPS = {
    False: 'not_sent', 'rejected': 'rejected', 'send_timeout': 'timeout', 'cancel_timeout': 'timeout',
    'confirmed_warning': 'warning', 'sent': 'waiting', 'cancel_sent': 'waiting', 'cancel_pending': 'waiting',
    'cancelled': 'cancelled', 'confirmed': 'confirmed'}
# the groups nothing is left to do for
DONE = ('confirmed', 'cancelled')
GROSS_PATH = '//*[local-name()="invoiceGrossAmountHUF"]'


class OmL10nHuNavCheck(models.AbstractModel):
    """The customer invoices and credit notes of a period against the NAV Online Invoice: not sent, rejected, timed
    out, confirmed with warnings, waiting, cancelled and confirmed, with the gross amount of the books next to the one
    of the XML file that was sent. Read only: it reads what the Hungarian localization keeps on the invoices and asks
    nothing from NAV."""
    _name = 'om.l10n.hu.nav.check'
    _inherit = 'om.dynamic.report'
    _description = 'NAV Online Invoice Check'

    _report_name = 'NAV Online Invoice Check'
    _report_description = _lt("Customer invoices not sent to NAV, rejected or with warnings.")
    _report_sequence = 72
    _report_icon = 'fact_check'
    _report_section = 'hungary'
    _report_rounding = False

    @api.model
    def _om_report_title(self):
        return self.env._("NAV Online Invoice Check")

    @api.model
    def _om_sections(self):
        return {**super()._om_sections(), 'hungary': self.env._("Hungary")}

    @api.model
    def _fx_companies(self):
        return super()._fx_companies().filtered(lambda company: company.account_fiscal_country_id.code == 'HU')

    @api.model
    def _om_notice(self, options):
        if not super()._fx_companies().filtered(lambda company: company.account_fiscal_country_id.code == 'HU'):
            return self.env._("Choose a Hungarian company in the company switcher.")
        return ''

    @api.model
    def _om_toggles(self):
        return [{'key': 'to_do', 'label': self.env._("Only what is left to do"), 'default': True,
                 'help': self.env._("The confirmed and cancelled invoices show only when their amount differs from "
                                    "the XML file sent.")}]

    @api.model
    def _om_choices(self):
        return []

    @api.model
    def _om_name_label(self, options):
        return self.env._("Invoice")

    @api.model
    def _om_get_columns(self, options):
        return [
            {'key': 'date', 'label': self.env._("Invoice Date"), 'type': 'date'},
            {'key': 'partner', 'label': self.env._("Customer"), 'type': 'char'},
            {'key': 'sent', 'label': self.env._("Sent On"), 'type': 'date'},
            {'key': 'transaction', 'label': self.env._("Transaction Code"), 'type': 'char', 'visible': False},
            {'key': 'message', 'label': self.env._("Message of NAV"), 'type': 'char'},
            {'key': 'gross', 'label': self.env._("Gross (Books)"), 'type': 'monetary', 'optional': False},
            {'key': 'gross_sent', 'label': self.env._("Gross (Sent)"), 'type': 'monetary', 'blank_zero': True},
            {'key': 'difference', 'label': self.env._("Difference"), 'type': 'monetary', 'blank_zero': True},
        ]

    @api.model
    def _hu_group_label(self, key):
        return {
            'not_sent': self.env._("Not sent to NAV"),
            'rejected': self.env._("Rejected by NAV"),
            'timeout': self.env._("No answer from NAV (timeout)"),
            'warning': self.env._("Confirmed with warnings"),
            'waiting': self.env._("Waiting for NAV"),
            'cancelled': self.env._("Cancelled"),
            'confirmed': self.env._("Confirmed"),
        }[key]

    @api.model
    def _hu_moves(self, options):
        return self.env['account.move'].search([
            ('company_id', 'in', self._odr_company_ids()), ('move_type', 'in', self.env['account.move'].get_sale_types()),
            ('invoice_date', '>=', options['date_from']), ('invoice_date', '<=', options['date_to']),
            '|', ('state', '=', 'posted'), ('l10n_hu_edi_state', '=', 'cancelled'),
        ], order='invoice_date, name, id')

    @api.model
    def _hu_gross(self, move):
        """The gross amount of an invoice in HUF, as the XML file of the localization takes it."""
        huf = self.env.ref('base.HUF')
        if move.company_id.currency_id == huf:
            return move.amount_total_signed
        return huf.round(move.amount_total_in_currency_signed * move._l10n_hu_get_currency_rate())

    @api.model
    def _hu_gross_sent(self, move):
        """The gross amount in HUF of the XML file kept on the invoice, None without a file or an amount in it."""
        if not move.l10n_hu_edi_attachment or not move.l10n_hu_edi_state:
            return None
        try:
            root = etree.fromstring(move.l10n_hu_edi_attachment.content,
                                    parser=etree.XMLParser(resolve_entities=False, no_network=True))
            found = root.xpath(GROSS_PATH)
            return float(found[0].text) if found else None
        except (etree.XMLSyntaxError, ValueError, TypeError):
            return None

    @api.model
    def _hu_message(self, move):
        messages = move.l10n_hu_edi_messages or {}
        texts = [messages.get('error_title') or '', *(messages.get('errors') or [])]
        return ' - '.join(html2plaintext(str(text)).strip() for text in texts if text)

    @api.model
    def _om_compute(self, options):
        currency = self._om_currency()
        groups = {key: [] for key in GROUPS}
        for move in self._hu_moves(options):
            group = STATE_GROUPS.get(move.l10n_hu_edi_state, 'waiting')
            gross, sent = self._hu_gross(move), self._hu_gross_sent(move)
            # a rejected file is not at NAV
            difference = gross - sent if sent is not None and group != 'rejected' else 0.0
            if options.get('to_do') and group in DONE and (currency.is_zero(difference) or group == 'cancelled'):
                continue
            groups[group].append((move, {
                'date': str(move.invoice_date), 'partner': move.commercial_partner_id.name or '',
                'sent': move.l10n_hu_edi_send_time and str(move.l10n_hu_edi_send_time.date()),
                'transaction': move.l10n_hu_edi_transaction_code or '', 'message': self._hu_message(move),
                'gross': gross, 'gross_sent': sent or 0.0, 'difference': difference}))
        keys = ('gross', 'gross_sent', 'difference')
        tree = []
        total = dict.fromkeys(keys, 0.0)
        for group, found in groups.items():
            if not found:
                continue
            values = {key: sum(row[key] for _move, row in found) for key in keys}
            for key in keys:
                total[key] += values[key]
            line_id = 'group-%s' % group
            name = self._hu_group_label(group)
            children = []
            for move, row in found:
                child_id = '%s|move-%s' % (line_id, move.id)
                children.append(self._odr_node(child_id, move.name or '/', self._om_line(
                    child_id, move.name or '/', row, parent_id=line_id, level=1, kind='detail',
                    open_record=('account.move', move.id))))
            tree.append(self._odr_node(line_id, name, self._om_line(
                line_id, name, values, kind='leaf', has_children=True, count=len(children), drill=True,
                drill_label=self.env._("Invoices")), children))
        if options['search']:
            tree = self._om_search_tree(tree, options['search'])
        return {'tree': tree, 'total': total if tree else False,
                'moves': {group: [move.id for move, _row in found] for group, found in groups.items()}}

    @api.model
    def _odr_detail_lines(self, data, options, line, offset, limit):
        return [], 0

    @api.model
    def _om_line_action(self, options, line_id):
        group = (line_id or '').removeprefix('group-')
        ids = self._om_compute_cached(options)['moves'].get(group)
        if not ids:
            return False
        return {
            'type': 'ir.actions.act_window',
            'name': self._hu_group_label(group),
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'views': [(self.env.ref('account.view_out_invoice_tree').id, 'list'), (False, 'form')],
            'domain': [('id', 'in', ids)],
            'context': {'create': False},
        }

    @api.model
    def _om_export_extra(self, options):
        return {'note': self.env._(
            "Status kept on the invoices by the Hungarian localization; nothing is asked from NAV. Amounts in HUF.")}
