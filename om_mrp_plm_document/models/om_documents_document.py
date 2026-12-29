from odoo import api, fields, models

from odoo.addons.om_mrp_plm.models.mrp_bom import OWN_EDIT

DRAWING_FIELDS = {
    'name', 'active', 'attachment_id', 'datas', 'file_name', 'type', 'url', 'res_model', 'res_id', 'record_ref',
}


class OmDocumentsDocument(models.Model):
    _inherit = 'om.documents.document'

    om_plm_key = fields.Integer(
        string="Revision Key", copy=False, readonly=True,
        help="The same on the copies of a drawing in the other revisions, to compare them.")

    def _om_plm_boms(self):
        ids = {document.res_id for document in self.sudo() if document.res_model == 'mrp.bom' and document.res_id}
        return self.env['mrp.bom'].browse(ids).exists()

    def _om_plm_check_drawing_edit(self):
        """ The drawings of a revision are edited by who can edit the revision, as long as it can be edited. """
        boms = self._om_plm_boms()
        if boms and self.env.context.get('om_plm_own_edit') is not OWN_EDIT:
            boms.check_access('write')
            old = boms.sudo().filtered(lambda bom: bom.om_revision_state == 'old')
            if old:
                # also for the uploads from a link, made without a user
                old._om_plm_raise_old()
            boms._om_plm_check_edit()
        return boms

    @api.model_create_multi
    def create(self, vals_list):
        documents = super().create(vals_list)
        documents._om_plm_check_drawing_edit()._om_plm_edited()
        return documents

    def write(self, vals):
        if not DRAWING_FIELDS & vals.keys():
            return super().write(vals)
        before = self._om_plm_check_drawing_edit()
        res = super().write(vals)
        (before | self._om_plm_check_drawing_edit())._om_plm_edited()
        return res

    def unlink(self):
        boms = self._om_plm_check_drawing_edit()
        res = super().unlink()
        boms._om_plm_edited()
        return res
