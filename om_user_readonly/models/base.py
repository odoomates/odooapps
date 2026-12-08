# Odoo decides in ir.model.access on which models a user may create, edit
# or delete, and in ir.rule on which records: a read-only user gets none, but
# for the records a session needs (see readonly.py). Views lose their create,
# edit and delete buttons the same way Odoo hides them for missing rights.
from lxml import etree

from odoo import api, models, tools
from odoo.exceptions import AccessError
from odoo.osv import expression
from odoo.tools import config

from .readonly import is_readonly, refused, session_domain


class IrModelAccess(models.Model):
    _inherit = 'ir.model.access'

    @tools.ormcache('self.env.uid', 'mode')
    def _get_allowed_models(self, mode='read'):
        models_allowed = super()._get_allowed_models(mode)
        if mode == 'read' or not is_readonly(self.env):
            return models_allowed
        return frozenset(
            name for name in models_allowed
            if name in self.env and session_domain(self.env, name, mode) is not None
        )

    @api.model
    def check(self, model, mode='read', raise_exception=True):
        if (raise_exception and mode != 'read' and not self.env.su and is_readonly(self.env)
                and model not in self._get_allowed_models(mode)):
            raise AccessError(refused(self.env).args[0])
        return super().check(model, mode, raise_exception)


class IrRule(models.Model):
    _inherit = 'ir.rule'

    @api.model
    @tools.conditional(
        'xml' not in config['dev_mode'],
        tools.ormcache('self.env.uid', 'self.env.su', 'model_name', 'mode',
                       'tuple(self._compute_domain_context_values())'),
    )
    def _compute_domain(self, model_name, mode="read"):
        domain = super()._compute_domain(model_name, mode)
        if mode == 'read' or self.env.su or not is_readonly(self.env):
            return domain
        allowed = session_domain(self.env, model_name, mode)
        if allowed is None:
            return expression.FALSE_DOMAIN
        return expression.AND([domain, allowed])

    def _make_access_error(self, operation, records):
        if operation != 'read' and is_readonly(self.env):
            return AccessError(refused(self.env).args[0])
        return super()._make_access_error(operation, records)


class Base(models.AbstractModel):
    _inherit = 'base'

    @api.model
    def get_view(self, view_id=None, view_type='form', **options):
        result = super().get_view(view_id, view_type, **options)
        if view_type not in ('form', 'tree', 'kanban') or not is_readonly(self.env):
            return result
        tree = etree.fromstring(result['arch'])
        if tree.tag not in ('form', 'tree', 'kanban'):
            return result
        # the same values Odoo sets for missing rights; the own contact is
        # changed through the preferences only
        for operation, attribute in (('create', 'create'), ('write', 'edit'), ('unlink', 'delete')):
            if self._name == 'res.partner' or session_domain(self.env, self._name, operation) is None:
                tree.set(attribute, 'False')
        return dict(result, arch=etree.tostring(tree, encoding='unicode'))
