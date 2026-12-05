import uuid

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError

PINT_AE_CUSTOMIZATION_ID = 'urn:peppol:pint:billing-1@ae-1'

# Invoice transaction type flags (BTAE-02), in the order of the PINT AE list: one digit each, '1' when it applies.
AE_TRANSACTION_FLAGS = [
    'om_ae_free_trade_zone',
    'om_ae_deemed_supply',
    'om_ae_profit_margin',
    'om_ae_summary',
    'om_ae_continuous',
    'om_ae_disclosed_agent',
    'om_ae_ecommerce',
    'om_ae_export',
]

AE_CREDIT_NOTE_REASONS = [
    ('DL8.61.1.A', "The supply was cancelled"),
    ('DL8.61.1.B', "The tax treatment changed with the nature of the supply"),
    ('DL8.61.1.C', "The agreed consideration was altered (e.g. bad debt relief)"),
    ('DL8.61.1.D', "Goods or services returned and consideration refunded"),
    ('DL8.61.1.E', "Tax charged or tax treatment applied in error"),
    ('VD', "Volume discount"),
]


class AccountMove(models.Model):
    _inherit = 'account.move'

    om_ae_free_trade_zone = fields.Boolean(string="Free Trade Zone", copy=False)
    om_ae_deemed_supply = fields.Boolean(string="Deemed Supply", copy=False)
    om_ae_profit_margin = fields.Boolean(string="Profit Margin Scheme", copy=False)
    om_ae_summary = fields.Boolean(string="Summary Invoice", copy=False)
    om_ae_continuous = fields.Boolean(string="Continuous Supply", copy=False)
    om_ae_disclosed_agent = fields.Boolean(string="Disclosed Agent Billing", copy=False)
    om_ae_ecommerce = fields.Boolean(string="Supply through E-commerce", copy=False)
    om_ae_export = fields.Boolean(
        string="Export",
        compute='_compute_om_ae_export', store=True, readonly=False, copy=False,
        help="Ticked by default when the customer is outside the UAE.",
    )
    om_ae_beneficiary_id = fields.Char(
        string="Beneficiary ID",
        copy=False,
        help="Identifier of the beneficiary of a supply involving a free trade zone.",
    )
    om_ae_principal_id = fields.Char(
        string="Principal TRN",
        copy=False,
        help="TRN of the principal on whose behalf a disclosed agent invoices.",
    )
    om_ae_period_start = fields.Date(string="Invoicing Period Start", copy=False)
    om_ae_period_end = fields.Date(string="Invoicing Period End", copy=False)
    om_ae_credit_reason = fields.Selection(
        selection=AE_CREDIT_NOTE_REASONS,
        string="Credit Note Reason",
        copy=False,
        help="Reason of the credit note required in the UAE e-invoice. A volume discount is given without a "
             "preceding invoice.",
    )
    om_ae_show_einvoice = fields.Boolean(compute='_compute_om_ae_show_einvoice')

    @api.depends('partner_id.country_id', 'move_type')
    def _compute_om_ae_export(self):
        for move in self:
            country = move.partner_id.commercial_partner_id.country_id
            move.om_ae_export = bool(move.is_sale_document() and country and country.code != 'AE')

    @api.depends('country_code', 'move_type')
    def _compute_om_ae_show_einvoice(self):
        for move in self:
            move.om_ae_show_einvoice = move.country_code == 'AE' and move.move_type in ('out_invoice', 'out_refund')

    # -------------------------------------------------------------------------
    # PINT AE values
    # -------------------------------------------------------------------------

    def _om_ae_get_uuid(self):
        """Unique identifier number (BTAE-07), derived from the database and the invoice so that it never changes
        and needs no stored field."""
        self.ensure_one()
        dbuuid = self.env['ir.config_parameter'].sudo().get_str('database.uuid')
        return str(uuid.uuid5(uuid.UUID(dbuuid), f'om_l10n_ae_einvoice/{self.id}'))

    def _om_ae_transaction_type_code(self):
        self.ensure_one()
        return ''.join('1' if self[field] else '0' for field in AE_TRANSACTION_FLAGS)

    # -------------------------------------------------------------------------
    # Files
    # -------------------------------------------------------------------------

    def _om_ae_pint_attachment(self):
        self.ensure_one()
        attachment = self.ubl_cii_xml_id
        if attachment and attachment.name.endswith('_pint_ae.xml'):
            return attachment
        return self.env['ir.attachment']

    def _om_ae_generate_pint_files(self):
        """Create the PINT AE XML file of the invoices that have none yet, after checking all of them.
        A file already on an invoice is kept as it is: it is the file that was handed over."""
        builder = self.env['account.edi.xml.pint_ae']
        todo = []
        errors = []
        for move in self:
            if move.move_type not in ('out_invoice', 'out_refund') or move.state != 'posted':
                errors.append(self.env._("%s: only posted customer invoices and credit notes have a PINT AE file.", move.display_name))
                continue
            if move._om_ae_pint_attachment():
                continue
            if move.ubl_cii_xml_id:
                errors.append(self.env._(
                    "%(move)s already has an e-invoice file in another format (%(file)s).",
                    move=move.display_name, file=move.ubl_cii_xml_id.name,
                ))
                continue
            xml_content, move_errors = builder._export_invoice(move)
            if move_errors:
                errors.append("%s:\n- %s" % (move.display_name, "\n- ".join(sorted(move_errors))))
                continue
            todo.append((move, xml_content))
        if errors:
            raise UserError(self.env._("The PINT AE files cannot be created:\n\n%s", "\n\n".join(errors)))
        for move, xml_content in todo:
            filename = builder._export_invoice_filename(move)
            self.env['ir.attachment'].create({
                'name': filename,
                'raw': xml_content,
                'mimetype': 'application/xml',
                'res_model': move._name,
                'res_id': move.id,
                'res_field': 'ubl_cii_xml_file',
            })
            move.invalidate_recordset(['ubl_cii_xml_file', 'ubl_cii_xml_id'])
            move.message_post(body=Markup("%s") % self.env._("PINT AE e-invoice file %s created.", filename))

    def action_om_ae_pint_download(self):
        """Create the missing PINT AE files and download them (one XML, or a ZIP for several invoices)."""
        if not self:
            return False
        self._om_ae_generate_pint_files()
        return {
            'type': 'ir.actions.act_url',
            'url': f'/account/download_invoice_documents/{",".join(map(str, self.ids))}/pint_ae',
            'target': 'download',
        }

    def _get_invoice_legal_documents(self, filetype, allow_fallback=False):
        # EXTENDS account_edi_ubl_cii
        if filetype == 'pint_ae':
            self.ensure_one()
            if attachment := self._om_ae_pint_attachment():
                return [{
                    'filename': attachment.name,
                    'filetype': 'xml',
                    'content': attachment.raw,
                }]
            return []
        return super()._get_invoice_legal_documents(filetype, allow_fallback=allow_fallback)

    # -------------------------------------------------------------------------
    # Import
    # -------------------------------------------------------------------------

    def _get_import_file_type(self, file_data):
        # EXTENDS 'account_edi_ubl_cii'
        tree = file_data['xml_tree']
        if tree is not None and tree.findtext('{*}CustomizationID') == PINT_AE_CUSTOMIZATION_ID:
            return 'account.edi.xml.pint_ae'
        return super()._get_import_file_type(file_data)
