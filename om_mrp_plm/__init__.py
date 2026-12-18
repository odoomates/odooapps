from . import models
from . import wizard


def uninstall_hook(env):
    """ The changes not applied go with the module: their proposals would stay as archived bills of materials. """
    changes = env['om.mrp.change'].with_context(active_test=False).search([('state', '!=', 'done')])
    changes.state = 'cancel'
    changes.unlink()
