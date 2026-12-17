from odoo import models


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    def session_info(self):
        """ Tell the browser which files it opens in the preview, and how large they may be. """
        info = super().session_info()
        if self.env.user._is_internal():
            params = self.env['ir.config_parameter'].sudo()
            info['om_file_preview'] = {
                'office': params.get_bool('om_file_preview.office', True),
                'text': params.get_bool('om_file_preview.text', True),
                'mail': params.get_bool('om_file_preview.mail', True),
                'drawing': params.get_bool('om_file_preview.drawing', True),
                'thumbnails': params.get_bool('om_file_preview.thumbnails', True),
                'max_size': max(params.get_int('om_file_preview.max_size', 50), 1),
                'exact': bool(self.env['om.file.conversion']._get_converter()),
            }
        return info
