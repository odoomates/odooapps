from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain
from odoo.tools.safe_eval import datetime, dateutil, safe_eval, time

MASK = '••••'


def mask_value(field, value):
    """What the AI sees of a masked field: that it is filled, and the end of a
    long text."""
    if field.type in ('integer', 'float', 'monetary', 'boolean'):
        return MASK
    if not value:
        return False
    if isinstance(value, str) and field.type in ('char', 'text') and len(value) > 8:
        return MASK + value[-4:]
    return MASK


class OmAiPrivacyRule(models.Model):
    """What no AI may see, whatever the user who asks may read. A rule only
    takes away: the access rights and record rules of the user always apply,
    and so do the rules other modules add for their own connections."""
    _name = 'om.ai.privacy.rule'
    _description = 'AI Privacy Rule'
    _order = 'model, id'
    _rec_name = 'model_id'

    model_id = fields.Many2one('ir.model', required=True, ondelete='cascade', index=True,
                               domain=[('transient', '=', False), ('abstract', '=', False)])
    model = fields.Char(related='model_id.model', string='Technical Name', store=True)
    active = fields.Boolean(default=True)
    protection = fields.Selection([
        ('model', 'Keep the whole model away'),
        ('parts', 'Keep some fields or records away'),
    ], default='model', required=True,
        help='The whole model: the AI cannot list, read, count or change these records, and sees only the number of '
             'a record linked elsewhere.')
    hidden_field_ids = fields.Many2many(
        'ir.model.fields', 'om_ai_privacy_rule_hidden_rel', 'rule_id', 'field_id', string='Hidden Fields',
        help='Left out of all the AI reads, filters, sorts, groups and changes, also through related fields and the '
             'totals Odoo calculates from them.')
    masked_field_ids = fields.Many2many(
        'ir.model.fields', 'om_ai_privacy_rule_masked_rel', 'rule_id', 'field_id', string='Masked Fields',
        help='The AI only learns that the field is filled, and the last 4 characters of a long text. It cannot '
             'filter, sort or group on it.')
    record_domain = fields.Char(
        string='Records the AI May Reach',
        help='The other records of the model are out of reach. Empty for every record the user may see. The filter '
             'may use user, company_id and company_ids.')
    note = fields.Char(help='Why the rule exists, for the other administrators.')

    _model_unique = models.Constraint('UNIQUE(model_id)', 'This model already has a privacy rule.')

    @api.constrains('model_id', 'protection', 'hidden_field_ids', 'masked_field_ids', 'record_domain')
    def _check_protection(self):
        for rule in self.filtered(lambda item: item.protection == 'parts'):
            self._validate_protection(rule)

    @api.onchange('model_id')
    def _onchange_model_id(self):
        for rule in self:
            rule.hidden_field_ids = rule.hidden_field_ids.filtered(lambda f: f.model_id == rule.model_id)
            rule.masked_field_ids = rule.masked_field_ids.filtered(lambda f: f.model_id == rule.model_id)

    @api.model_create_multi
    def create(self, vals_list):
        self.env.transaction.invalidate_ormcache()
        return super().create(vals_list)

    def write(self, vals):
        self.env.transaction.invalidate_ormcache()
        return super().write(vals)

    def unlink(self):
        self.env.transaction.invalidate_ormcache()
        return super().unlink()

    # ------------------------------------------------------------------
    # Shared with the modules that keep rules of their own: any record with
    # model_id, hidden_field_ids, masked_field_ids and record_domain
    # ------------------------------------------------------------------
    @api.model
    def _validate_protection(self, line):
        """Check the fields and the record filter of a line."""
        line = line.sudo()
        if (line.hidden_field_ids | line.masked_field_ids).filtered(lambda field: field.model_id != line.model_id):
            raise ValidationError(self.env._('The hidden and masked fields must be fields of %s.', line.model_id.name))
        if not line.record_domain or line.model_id.model not in self.env:
            return
        try:
            self.env[line.model_id.model].sudo().search_count(self._eval_record_domain(line.record_domain), limit=1)
        except Exception as error:
            raise ValidationError(self.env._('The record filter of %(model)s is not valid: %(error)s',
                                             model=line.model_id.name, error=error)) from None

    @api.model
    def _eval_record_domain(self, text):
        return Domain(safe_eval(text or '[]', {
            'uid': self.env.uid,
            'user': self.env.user.sudo(),
            'company_id': self.env.company.id,
            'company_ids': self.env.companies.ids,
            'time': time,
            'datetime': datetime,
            'relativedelta': dateutil.relativedelta.relativedelta,
            'context_today': lambda: fields.Date.context_today(self),
        }))

    @api.model
    def _line_protection(self, line):
        return {
            'hidden': frozenset(line.hidden_field_ids.mapped('name')),
            'masked': frozenset(line.masked_field_ids.mapped('name')),
            'domains': (line.record_domain,) if line.record_domain and line.record_domain.strip() != '[]' else (),
        }

    @api.model
    @api.ormcache()
    def _rules_data(self):
        """{model: protection} of the active rules."""
        return {
            rule.model: {'blocked': True, 'hidden': frozenset(), 'masked': frozenset(), 'domains': ()}
            if rule.protection == 'model' else self._line_protection(rule)
            for rule in self.sudo().search([])}
