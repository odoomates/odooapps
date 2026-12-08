# _access_domain() is where Odoo 20 decides on which records a user may
# create, edit or delete: a read-only user gets none, but for the records a
# session needs (see readonly.py). Views lose their create, edit and delete
# buttons the same way Odoo hides them for missing rights.
from lxml import etree

from odoo import api, models
from odoo.exceptions import AccessError
from odoo.fields import Domain

from .readonly import is_readonly, refused, session_domain


class Base(models.AbstractModel):
    _inherit = 'base'

    @api.model
    @api.ormcache('operation', 'self.env._access_context')
    def _access_domain(self, operation):
        # not short circuited on self.env.su: the cache key lacks the
        # superuser flag (Odoo does not ask on sudo anyway)
        domain = super()._access_domain(operation)
        if operation == 'read' or domain.is_false() or not is_readonly(self.env):
            return domain
        allowed = session_domain(self.env, self._name, operation)
        if allowed is None:
            return Domain.FALSE
        return domain & allowed

    def _make_access_error_message(self, operation, domain):
        if operation != 'read' and is_readonly(self.env):
            return AccessError(refused(self.env).args[0])
        return super()._make_access_error_message(operation, domain)

    @api.model
    def get_view(self, view_id=None, view_type='form', **options):
        result = super().get_view(view_id, view_type, **options)
        if view_type not in ('form', 'list', 'kanban') or not is_readonly(self.env):
            return result
        tree = etree.fromstring(result['arch'])
        if tree.tag not in ('form', 'list', 'kanban'):
            return result
        # the same values Odoo sets for missing rights; the own contact is
        # changed through the preferences only
        for operation, attribute in (('create', 'create'), ('write', 'edit'), ('unlink', 'delete')):
            if self._name == 'res.partner' or session_domain(self.env, self._name, operation) is None:
                tree.set(attribute, 'False')
        return dict(result, arch=etree.tostring(tree, encoding='unicode'))
