# What a data rule may open beyond Odoo: the data never granted, the company
# cap, and the records a grant adds.
#
# A grant only adds records to those Odoo gives. What it adds always passes the
# record rules that apply to everyone (multi-company), and never leaves the
# companies of the user, whatever its filter says.
from odoo import api, models
from odoo.exceptions import AccessError
from odoo.osv import expression
from odoo.tools.safe_eval import safe_eval

# Granting them would hand over the administration of the database, secrets, or
# the private messages of others.
BLOCKED_PREFIXES = (
    'ir.', 'base.', 'base_', 'res.users', 'res.groups', 'res.config', 'om.access.', 'om.user.audit', 'auth',
    'mail.message', 'change.password', 'bus.', 'discuss.', 'certificate.',
)
BLOCKED_MODELS = frozenset({
    'res.company', 'res.device', 'res.device.log', 'mail.mail', 'mail.scheduled.message', 'mail.template', 'mail.notification',
    'mail.tracking.value', 'fetchmail.server', 'payment.provider', 'payment.token', 'iap.account',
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
            return expression.TRUE_DOMAIN
        companies = self.env.companies.sudo()
        if scope == 'parent':
            companies = companies.filtered(lambda company: not (company.parent_ids - company) & companies)
        return ['|', (name, '=', False), (name, 'parent_of', companies.ids)]


class IrModelAccess(models.Model):
    _inherit = 'ir.model.access'

    def _om_with_grants(self, model_names, rules, mode):
        """ ``model_names`` with the data whose right is granted by a profile. """
        return model_names | {
            name for name in rules.granted_rights(mode) if name in self.env and self.env[name]._om_grantable()}


class IrRule(models.Model):
    _inherit = 'ir.rule'

    @api.model
    def _om_everyone_domain(self, model_name, mode):
        """ The record rules of no group, and the ones of the models it extends. """
        model = self.env[model_name]
        domains = [
            [(field_name, 'any', domain)] for parent_name, field_name in model._inherits.items()
            if (domain := self._compute_domain(parent_name, mode))]
        eval_context = self._eval_context()
        for rule in self._get_rules(model_name, mode=mode).sudo():
            if not rule.groups and rule.domain_force:
                domains.append(safe_eval(rule.domain_force, eval_context))
        return expression.AND(domains)

    @api.model
    def _om_granted_domain(self, model_name, mode, grants):
        """ The records ``grants``, ((filter terms, company scope), ...), add for the current user. """
        model = self.env[model_name]
        if not grants or not model._om_grantable():
            return expression.FALSE_DOMAIN
        eval_context = self.env['om.access.profile']._om_eval_context()
        added = expression.OR([
            expression.AND([*(safe_eval(term, eval_context) for term in terms), model._om_company_cap(scope)])
            for terms, scope in grants])
        return expression.AND([self._om_everyone_domain(model_name, mode), added])

    @api.model
    def _om_grant_effect(self, model_name, terms, scope, right):
        """ (records read without the grant, with it) by the current user, for
        the warning of a data rule. None when it cannot be told. """
        model = self.env[model_name]
        try:
            core = expression.FALSE_DOMAIN
            if self.env['ir.model.access']._om_core_allows(model_name, 'read'):
                core = self._om_core_domain(model_name, 'read')
            elif not right:
                return 0, 0
            eval_context = self.env['om.access.profile']._om_eval_context()
            own = expression.AND([safe_eval(term, eval_context) for term in terms])
            granted = self._om_granted_domain(model_name, 'read', ((terms, scope),))
            records = model.sudo()
            return (records.search_count(expression.AND([core, own])),
                    records.search_count(expression.AND([expression.OR([core, granted]), own])))
        except (AccessError, ValueError, TypeError, KeyError):
            return None  # a filter being typed
