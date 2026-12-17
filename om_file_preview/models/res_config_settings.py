from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    om_file_preview_office = fields.Boolean(
        string='Office Documents', default=True, config_parameter='om_file_preview.office')
    om_file_preview_text = fields.Boolean(
        string='Text, Markdown and Code', default=True, config_parameter='om_file_preview.text')
    om_file_preview_mail = fields.Boolean(
        string='E-mails and Archives', default=True, config_parameter='om_file_preview.mail')
    om_file_preview_drawing = fields.Boolean(
        string='Photos and Drawings', default=True, config_parameter='om_file_preview.drawing')
    om_file_preview_thumbnails = fields.Boolean(
        string='File Thumbnails', default=True, config_parameter='om_file_preview.thumbnails')
    om_file_preview_max_size = fields.Integer(
        string='Largest File (MB)', default=50, config_parameter='om_file_preview.max_size')
    om_file_preview_exact = fields.Boolean(
        string='Exact Layout', default=True, config_parameter='om_file_preview.exact')
    om_file_preview_converter = fields.Boolean(compute='_compute_om_file_preview_converter')

    @api.depends('company_id')
    def _compute_om_file_preview_converter(self):
        self.om_file_preview_converter = bool(self.env['om.file.conversion']._find_converter())
