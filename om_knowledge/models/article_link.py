from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError


class OmKnowledgeArticleLink(models.Model):
    _name = 'om.knowledge.article.link'
    _description = 'Knowledge Article Link to a Record'
    _order = 'id'

    article_id = fields.Many2one('om.knowledge.article', required=True, index=True, ondelete='cascade')
    res_model = fields.Char('Model', required=True, index=True)
    res_id = fields.Many2oneReference('Record', model_field='res_model', required=True, index=True)
    res_name = fields.Char('Record Name', compute='_compute_res_name')

    _unique_link = models.Constraint(
        'UNIQUE(article_id, res_model, res_id)', 'This article is already linked to this record.')

    @api.depends('res_model', 'res_id')
    def _compute_res_name(self):
        for link in self:
            record = link._get_record()
            link.res_name = record.display_name if record else self.env._('Restricted record')

    def _get_record(self):
        """The linked record, if it still exists and the user may read it."""
        self.ensure_one()
        if self.res_model not in self.env:
            return None
        record = self.env[self.res_model].browse(self.res_id).exists()
        return record if record and record.has_access('read') else None

    @api.model
    def _check_record(self, res_model, res_id):
        if res_model not in self.env or self.env[res_model]._abstract or self.env[res_model]._transient:
            raise UserError(self.env._('Articles cannot be linked to this kind of record.'))
        record = self.env[res_model].browse(res_id).exists()
        if not record:
            raise UserError(self.env._('This record does not exist anymore.'))
        record.check_access('read')
        return record

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._check_record(vals.get('res_model'), vals.get('res_id'))
        return super().create(vals_list)

    def write(self, vals):
        if {'res_model', 'res_id', 'article_id'} & set(vals):
            raise AccessError(self.env._('Remove the link and add a new one instead.'))
        return super().write(vals)
