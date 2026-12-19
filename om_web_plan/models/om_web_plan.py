from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain
from odoo.tools.mimetypes import guess_mimetype

PLAN_IMAGE_MIMETYPES = ('image/png', 'image/jpeg', 'image/svg+xml', 'image/webp', 'image/gif')
PLAN_FIELDS = ('plan_id', 'plan_x', 'plan_y', 'plan_width', 'plan_height', 'plan_shape')


class OmWebPlan(models.Model):
    _name = 'om.web.plan'
    _description = 'Floor Plan'
    _order = 'sequence, id'

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    res_model = fields.Char(
        string="Model", required=True, index=True,
        help="Technical name of the model whose records are placed on this plan, e.g. stock.location.")
    company_id = fields.Many2one(
        'res.company', string="Company", default=lambda self: self.env.company, index='btree_not_null',
        help="Only the records of this company can be placed on the plan. Empty: all companies.")
    image = fields.Binary(
        string="Background", attachment=True,
        help="Drawing of the place: PNG, JPG, SVG, WEBP or GIF. Records are placed in percent of its "
             "size, so a new drawing of the same place keeps them where they are.")
    image_filename = fields.Char(string="Background File Name")
    record_count = fields.Integer(string="Placed Records", compute='_compute_record_count')

    @api.model
    def _plan_model_error(self, model_name):
        """ Reason why records of ``model_name`` cannot be placed on a plan, or ``False``. """
        if model_name not in self.env:
            return self.env._("The model %s does not exist.", model_name)
        model = self.env[model_name]
        missing = [name for name in PLAN_FIELDS if name not in model._fields]
        if missing or model._fields['plan_id'].comodel_name != self._name:
            return self.env._("The records of %s cannot be placed on a floor plan.", model_name)
        return False

    @api.constrains('res_model')
    def _check_res_model(self):
        for plan in self:
            error = self._plan_model_error(plan.res_model)
            if error:
                raise ValidationError(error)

    @api.constrains('image')
    def _check_image(self):
        for plan in self:
            if plan.image and guess_mimetype(plan.image.content) not in PLAN_IMAGE_MIMETYPES:
                raise ValidationError(self.env._(
                    "The background of %s must be a PNG, JPG, SVG, WEBP or GIF image.", plan.name))

    def _compute_record_count(self):
        counts = {}
        for res_model, plans in self.grouped('res_model').items():
            if not res_model or self._plan_model_error(res_model):
                continue
            Model = self.env[res_model]
            if not Model.has_access('read'):
                continue
            for plan, count in Model._read_group(Domain('plan_id', 'in', plans.ids), ['plan_id'], ['__count']):
                counts[plan.id] = count
        for plan in self:
            plan.record_count = counts.get(plan.id, 0)

    def write(self, vals):
        if 'res_model' in vals:
            for plan in self:
                if plan.res_model == vals['res_model'] or self._plan_model_error(plan.res_model):
                    continue
                # also the records the user cannot see: they would stay on a plan of another model
                placed = self.env[plan.res_model].sudo().with_context(active_test=False)
                if placed.search_count(Domain('plan_id', '=', plan.id), limit=1):
                    raise UserError(self.env._(
                        "Records are placed on %s: remove them from the plan before changing its model.",
                        plan.name))
        return super().write(vals)

    def _plan_image_data_url(self):
        """ Background as a data URL. The browser shows it in an image tag, where an SVG cannot run
        scripts; the attachment URL would serve an SVG uploaded by most users as plain text. """
        self.ensure_one()
        if not self.image:
            return False
        mimetype = guess_mimetype(self.image.content)
        if mimetype not in PLAN_IMAGE_MIMETYPES:
            return False
        return f"data:{mimetype};base64,{self.image.to_base64()}"

    def get_plan_image(self):
        """ Background of the plan shown by the floor plan view (data URL or ``False``). """
        self.ensure_one()
        self.check_access('read')
        return self._plan_image_data_url()

    def action_open_plan(self):
        """ Open the records of the plan in their floor plan view. """
        self.ensure_one()
        action = {
            'type': 'ir.actions.act_window',
            'name': self.name,
            'res_model': self.res_model,
            'views': [(False, 'plan'), (False, 'list'), (False, 'form')],
            'context': {'om_plan_id': self.id},
        }
        view = self.env['ir.ui.view'].search(
            [('model', '=', self.res_model), ('type', '=', 'plan'), ('mode', '=', 'primary')], limit=1)
        if not view:
            raise UserError(self.env._("No floor plan view is defined for %s.", self.res_model))
        return action
