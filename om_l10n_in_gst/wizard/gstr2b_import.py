from odoo import _, fields, models
from odoo.exceptions import UserError

from ..models import gstr2b_file


class Gstr2bImport(models.TransientModel):
    _name = 'om.l10n.in.gstr2b.import'
    _description = 'Import GSTR-2B'

    reconciliation_id = fields.Many2one('om.l10n.in.gstr2b', string='Reconciliation', required=True)
    data_file = fields.Binary(string='GSTR-2B File', required=True,
                              help="The GSTR-2B downloaded from the GST portal: JSON or Excel (.xlsx).")
    filename = fields.Char()

    def action_import(self):
        self.ensure_one()
        raw = self.data_file
        raw = bytes(getattr(raw, 'content', raw) or b'')
        try:
            parsed = gstr2b_file.parse(raw, self.filename or '')
        except gstr2b_file.Gstr2bFileError as error:
            raise UserError(_("This file cannot be read as a GSTR-2B: %(error)s", error=error)) from error
        self.reconciliation_id._om_import(parsed, self.filename or '')
        return {'type': 'ir.actions.act_window_close'}
