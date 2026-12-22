# What a data rule may open beyond Odoo: the data never granted, the company
# cap, and the records a grant adds.
#
# A grant only adds records to those Odoo gives. What it adds always passes the
# record rules that apply to everyone (multi-company), and never leaves the
# companies of the user, whatever its filter says.
from odoo import api, models
from odoo.exceptions import AccessError
from odoo.fields import Domain
from odoo.tools.safe_eval import safe_eval

from odoo.addons.base.models.ir_access import IN_SELECTION

from .base_model import core_domain

# Granting them would hand over the administration of the database, secrets, or
# the private messages of others.
BLOCKED_PREFIXES = (
    'ir.', 'base.', 'base_', 'res.users', 'res.groups', 'res.config', 'om.access.', 'om.user.audit', 'auth',
    'mail.message', 'change.password', 'bus.', 'discuss.', 'certificate.',
)
BLOCKED_MODELS = frozenset({
    'res.company', 'res.device', 'res.device.log', 'mail.mail', 'mail.scheduled.message', 'mail.template',
    'mail.notification', 'mail.tracking.value', 'fetchmail.server', 'payment.provider', 'payment.token', 'iap.account',
})
SENSITIVE_PREFIXES = ('hr.',)


class Base(models.AbstractModel):
    _inherit = 'base'

    @api.model
    def _om_grantable(self):
        """ Whether a profile may open this data beyond Odoo. """
        return not (self._abstract or self._transient or self._name in BLOCKED_MODELS
                    or self._name.startswith(BLOCKED_PREFIXES))

    @api.model
    def _om_company_field(self):
        """ The field holding the company of these records, or None. """
        for name in ('company_id', 'company_ids'):
            field = self._fields.get(name)
            if field is not None and field.comodel_name == 'res.company' and field._description_searchable:
                return name
        return None

    @api.model
    def _om_company_cap(self, scope):
        """ The records of the companies of the user: the ones enabled in the
        company switcher, always among those allowed on the user. As in Odoo, a
        branch also reads what its parent company shares. ``scope`` 'parent'
        leaves out the records of the branches. """
        name = self._om_company_field()
        if not name:
            return Domain.TRUE
        # as the user: a superuser environment does not check the companies it is asked for
        companies = self.sudo(False).env.companies.sudo()
        if scope == 'parent':
            companies = companies.filtered(lambda company: not (company.parent_ids - company) & companies)
        return Domain(name, '=', False) | Domain(name, 'parent_of', companies.ids)

    @api.model
    def _om_core_right(self, operation):
        """ Whether a group of the current user gives ``operation``, on some records at least. """
        group_ids = set(self.env.user._get_group_ids())
        return any(access.group_id in group_ids and access.operation in IN_SELECTION[operation]
                   for access in self.env['ir.access']._get_all_access().get(self._name, ()))

    @api.model
    def _om_everyone_domain(self, operation):
        """ The restrictions of no group, and the access to the models it extends. """
        IrAccess = self.env['ir.access']
        domains = []
        if self._check_inherits_access:
            domains = [Domain(field_name, 'any', self.env[parent_name]._access_domain(operation))
                       for parent_name, field_name in self._inherits.items()]
        eval_context = IrAccess._eval_context()
        for access in IrAccess._get_all_access().get(self._name, ()):
            if not access.group_id and access.operation in IN_SELECTION[operation]:
                domain = access.domain
                domains.append(domain if isinstance(domain, Domain) else Domain(safe_eval(domain, eval_context)))
        return Domain.AND(domains)

    @api.model
    def _om_granted_domain(self, operation, grants):
        """ The records ``grants``, ((filter terms, company scope), ...), add for the current user. """
        if not grants or not self._om_grantable():
            return Domain.FALSE
        eval_context = self.env['om.access.profile']._om_eval_context()
        added = Domain.OR([
            Domain.AND([Domain(safe_eval(term, eval_context)) for term in terms]) & self._om_company_cap(scope)
            for terms, scope in grants])
        return self._om_everyone_domain(operation) & added

    @api.model
    def _om_grant_effect(self, terms, scope, right):
        """ (records read without the grant, with it) by the current user, for
        the warning of a data rule. None when it cannot be told. """
        try:
            if not right and not self._om_core_right('read'):
                return 0, 0
            core = core_domain(self, 'read')
            eval_context = self.env['om.access.profile']._om_eval_context()
            own = Domain.AND([Domain(safe_eval(term, eval_context)) for term in terms])
            granted = self._om_granted_domain('read', ((terms, scope),))
            records = self.sudo()
            return records.search_count(core & own), records.search_count((core | granted) & own)
        except (AccessError, ValueError, TypeError, KeyError):
            return None  # a filter being typed
