import logging

from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.safe_eval import safe_eval

_logger = logging.getLogger(__name__)


def eval_domain(env, domain):
    """A domain written by the domain editor, evaluated without access to anything else."""
    if not domain or domain.strip() in ('', '[]'):
        return []
    return safe_eval(domain, {'uid': env.uid, 'context_today': fields.Date.context_today})


class OmReportLayoutRule(models.Model):
    """A condition of a layout: documents of a type that match it print with the layout."""
    _name = 'om.report.layout.rule'
    _description = 'Report Layout Condition'
    _order = 'sequence, id'

    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    layout_id = fields.Many2one('om.report.layout', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='layout_id.company_id', store=True, index=True)
    model_id = fields.Many2one(
        'ir.model', 'Document type', required=True, ondelete='cascade',
        domain="[('transient', '=', False)]",
        help='Documents of this type use the layout when they match the condition.')
    model_name = fields.Char(related='model_id.model', store=True, index=True)
    domain = fields.Char('Condition', help='Only the documents matching this condition. Empty: all of them.')
    report_ids = fields.Many2many(
        'ir.actions.report', 'om_report_layout_rule_report_rel', 'rule_id', 'report_id', 'Only for reports',
        domain="[('model', '=', model_name), ('report_type', 'like', 'qweb-pdf')]",
        help='Only when the document is printed with one of these reports. Empty: every report.')

    @api.constrains('domain', 'model_id')
    def _check_domain(self):
        for rule in self.filtered(lambda r: r.model_id and r.domain):
            try:
                self.env[rule.model_name].sudo().search_count(eval_domain(self.env, rule.domain), limit=1)
            except Exception as e:
                raise ValidationError(self.env._('The condition is not valid: %s', e)) from e

    @api.onchange('model_id')
    def _onchange_model_id(self):
        self.report_ids = self.report_ids.filtered(lambda r: r.model == self.model_name)

    @api.model
    def _om_match(self, company, record=None, report=None):
        """Layout of the first condition of `company` (in sequence) that `record` matches, for `report`."""
        if record is None:
            return self.env['om.report.layout']
        rules = self.search([('company_id', '=', company.id), ('layout_id.active', '=', True),
                             ('model_name', '=', record._name)])
        for rule in rules:
            if rule.report_ids and (not report or report not in rule.report_ids):
                continue
            if rule._om_matches_record(record):
                return rule.layout_id
        return self.env['om.report.layout']

    def _om_matches_record(self, record):
        """The condition is checked with the access rights of the printing user: a document they cannot
        read the condition fields of does not match."""
        self.ensure_one()
        if not self.domain:
            return True
        try:
            domain = eval_domain(self.env, self.domain)
            user_record = record.with_env(record.env(su=False))
            if not isinstance(record.id, int):
                return bool(user_record.filtered_domain(domain))
            # searched in the database: the record rules of the user apply to every model of the path
            return bool(user_record.search_count([('id', '=', record.id), *domain], limit=1))
        except Exception:  # a broken condition never breaks the print
            _logger.info('Report layout condition %s could not be checked', self.id, exc_info=True)
            return False
