from odoo import api, fields, models


class OmMrpBomContentMixin(models.AbstractModel):
    """ For the components, the by-products and the operations of a bill of materials: an edit follows the rules of
    the revision it belongs to. """
    _name = 'om.mrp.bom.content.mixin'
    _description = "Content of a BoM Revision"

    om_plm_key = fields.Integer(
        string="Revision Key", copy=False, readonly=True,
        help="The same on the copies of a line in the other revisions, to compare them.")

    def _om_plm_get_key(self):
        self.ensure_one()
        return self.om_plm_key or self.id

    @api.model_create_multi
    def create(self, vals_list):
        bom_ids = {vals['bom_id'] for vals in vals_list if vals.get('bom_id')}
        boms = self.env['mrp.bom'].browse(bom_ids)
        boms._om_plm_check_edit()
        records = super().create(vals_list)
        # the bill of materials may come from the defaults
        (records.bom_id - boms)._om_plm_check_edit()
        records.bom_id._om_plm_edited()
        return records

    def write(self, vals):
        boms = self.bom_id | self.env['mrp.bom'].browse(vals.get('bom_id') or [])
        boms._om_plm_check_edit()
        res = super().write(vals)
        if 'bom_id' in vals:
            # the rights on a line follow its bill of materials, the new one too
            self.check_access('write')
        boms._om_plm_edited()
        return res

    def unlink(self):
        boms = self.bom_id
        boms._om_plm_check_edit()
        res = super().unlink()
        boms.exists()._om_plm_edited()
        return res
