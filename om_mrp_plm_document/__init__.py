from . import models


def uninstall_hook(env):
    """ The folder of the drawings stays in Documents with the files in it. """
    folder = env.ref('om_mrp_plm_document.folder_boms', raise_if_not_found=False)
    if folder and env['om.documents.document'].with_context(active_test=False).search_count(
            [('folder_id', 'child_of', folder.id)], limit=1):
        env['ir.model.data'].search([
            ('module', '=', 'om_mrp_plm_document'), ('name', '=', 'folder_boms')]).unlink()
