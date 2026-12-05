from odoo import fields, models


class L10nInPanEntity(models.Model):
    _inherit = 'l10n_in.pan.entity'

    om_pan_status = fields.Selection([
        ('operative', 'Operative'),
        ('inoperative', 'Inoperative'),
    ], string='PAN Status', default='operative', tracking=True,
        help="An inoperative PAN (for example not linked with Aadhaar) is treated as no PAN: tax is deducted at the "
             "higher rate.")
    om_tds_transporter = fields.Boolean(
        string='Transporter (No TDS)', tracking=True,
        help="Contractor in the business of plying, hiring or leasing goods carriages who gave the declaration and "
             "PAN: no tax on contract payments.")
    om_tds_declaration_until = fields.Date(
        string='No Deduction Declaration Until', tracking=True,
        help="Declaration of no deduction (Form 15G / 15H or its 2025 Act equivalent) valid until this date.")
    om_tds_certificate_ids = fields.One2many(
        'om.l10n.in.tds.certificate', 'pan_entity_id', string='Lower Deduction Certificates')
    om_tds_certificate_count = fields.Integer(compute='_compute_om_tds_certificate_count')

    def _compute_om_tds_certificate_count(self):
        for pan in self:
            pan.om_tds_certificate_count = len(pan.om_tds_certificate_ids)

    def action_om_tds_certificates(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id('om_l10n_in_tds.action_om_tds_certificate')
        action['domain'] = [('pan_entity_id', '=', self.id)]
        action['context'] = {'default_pan_entity_id': self.id}
        return action
