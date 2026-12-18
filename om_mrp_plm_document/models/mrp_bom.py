from odoo import api, fields, models

from odoo.addons.om_mrp_plm.models.mrp_bom import OWN_EDIT


class MrpBom(models.Model):
    """ The documents linked to a revision are its drawings. The revisions share one folder in Documents. """
    _name = 'mrp.bom'
    _inherit = ['mrp.bom', 'om.documents.mixin']

    om_documents_folder_id = fields.Many2one(
        'om.documents.folder', string="Drawings Folder", copy=False, index='btree_not_null', ondelete='set null')

    def _get_documents_folder(self):
        root = self.env.ref('om_mrp_plm_document.folder_boms', raise_if_not_found=False)
        first = self.sudo()._om_plm_root()
        if not first:
            return super()._get_documents_folder()
        product = first.product_id or first.product_tmpl_id
        name = f"{product.display_name} ({first.code})" if first.code else product.display_name
        return first._om_documents_record_folder(root, 'om_documents_folder_id', {'name': name})

    def _om_documents_add_attachment(self, attachment):
        # a file posted in the discussion is no reason to change a revision that cannot be edited
        bom = self.sudo()
        if bom.om_revision_state == 'old' or bom.om_revision_state == 'current' and bom.om_change_control:
            return self.env['om.documents.document']
        return super()._om_documents_add_attachment(attachment)

    def _om_plm_drawings(self):
        return self.env['om.documents.document'].sudo().search(
            [('res_model', '=', self._name), ('res_id', 'in', self.ids)], order='id')

    def _om_plm_new_proposal(self, root):
        """ The proposal starts with the same drawings, as documents of its own. """
        proposal = super()._om_plm_new_proposal(root)
        for document in self.with_context(active_test=True)._om_plm_drawings():
            attachment = document.attachment_id.with_context(om_documents_no_sync=True).copy({
                'res_model': document._name, 'res_id': 0}) if document.attachment_id else document.attachment_id
            document.with_context(om_plm_own_edit=OWN_EDIT).create({
                'name': document.name,
                'type': document.type,
                'url': document.url,
                'file_name': document.file_name,
                'attachment_id': attachment.id,
                'description': document.description,
                'folder_id': document.folder_id.id,
                'owner_id': document.owner_id.id,
                'tag_ids': document.tag_ids.ids,
                'res_model': self._name,
                'res_id': proposal.id,
                'om_plm_key': document.om_plm_key or document.id,
            })
        return proposal

    def unlink(self):
        proposals = self.filtered(lambda bom: bom.sudo().om_revision_state == 'proposed')
        documents = proposals.with_context(active_test=False)._om_plm_drawings()
        res = super().unlink()
        documents.with_context(om_plm_own_edit=OWN_EDIT).unlink()
        return res

    def _om_plm_snapshot(self):
        snapshot = super()._om_plm_snapshot()
        snapshot['documents'] = [{
            'key': document.om_plm_key or document.id,
            'name': document.name,
            'url': document.url or False,
            'checksum': document.attachment_id.checksum or False,
        } for document in self.with_context(active_test=True)._om_plm_drawings()
            if document.attachment_id or document.url]
        return snapshot

    @api.model
    def _om_plm_sections(self):
        return {
            **super()._om_plm_sections(),
            'documents': (self.env._("Drawings"), 'om.documents.document', ('name',)),
        }

    @api.model
    def _om_plm_labels(self, model_name, names):
        labels = super()._om_plm_labels(model_name, names)
        if model_name == 'om.documents.document' and 'checksum' in labels:
            labels['checksum'] = self.env._("File")
        return labels

    @api.model
    def _om_plm_format(self, model_name, name, value, operations):
        if model_name == 'om.documents.document' and name == 'checksum' and value:
            return self.env._("version %s", value[:6])
        return super()._om_plm_format(model_name, name, value, operations)
