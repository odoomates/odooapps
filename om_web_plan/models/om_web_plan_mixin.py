from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain

# records drawn on one plan at most: a plan shows a building, not a database
PLAN_RECORD_LIMIT = 2000
UNPLACED_LIMIT = 80
# rounding margin of positions computed in the browser
PLAN_EPSILON = 0.01


class OmWebPlanMixin(models.AbstractModel):
    """ Position of a record on a floor plan, in percent of the plan so that it follows the size of
    the screen and of the background image. """
    _name = 'om.web.plan.mixin'
    _description = 'Floor Plan Position'

    plan_id = fields.Many2one(
        'om.web.plan', string="Floor Plan", copy=False, index='btree_not_null', ondelete='set null',
        domain=lambda self: [('res_model', '=', self._name)])
    plan_x = fields.Float(string="Plan Left (%)", copy=False, digits=(5, 2))
    plan_y = fields.Float(string="Plan Top (%)", copy=False, digits=(5, 2))
    plan_width = fields.Float(string="Plan Width (%)", copy=False, digits=(5, 2), default=8.0)
    plan_height = fields.Float(string="Plan Height (%)", copy=False, digits=(5, 2), default=8.0)
    plan_shape = fields.Selection(
        [('rectangle', "Rectangle"), ('circle', "Circle")], string="Plan Shape", default='rectangle')

    @api.constrains('plan_id', 'plan_x', 'plan_y', 'plan_width', 'plan_height')
    def _check_plan_position(self):
        for record in self:
            x, y = record.plan_x, record.plan_y
            width, height = record.plan_width, record.plan_height
            if not (0 <= x <= 100 and 0 <= y <= 100 and 0 < width <= 100 and 0 < height <= 100) or (
                    x + width > 100 + PLAN_EPSILON or y + height > 100 + PLAN_EPSILON):
                raise ValidationError(self.env._(
                    "%s must stay inside its floor plan: position and size are percentages of the plan.",
                    record.display_name))
            plan = record.plan_id
            if not plan:
                continue
            if plan.res_model != record._name:
                raise ValidationError(self.env._(
                    "%(record)s cannot be placed on %(plan)s, a floor plan of other records.",
                    record=record.display_name, plan=plan.name))
            company = record._plan_company()
            if plan.company_id and company and company != plan.company_id:
                raise ValidationError(self.env._(
                    "%(record)s belongs to %(company)s and cannot be placed on %(plan)s.",
                    record=record.display_name, company=company.name, plan=plan.name))

    def _plan_company(self):
        """ Company of the record, compared with the company of its plan. """
        self.ensure_one()
        field = self._fields.get('company_id')
        if field and field.type == 'many2one' and field.comodel_name == 'res.company':
            return self.company_id
        return self.env['res.company']

    @api.model
    def _plan_company_domain(self, plan):
        """ Records that can be placed on ``plan``: those of its company or of no company. """
        field = self._fields.get('company_id')
        if not plan.company_id or not field or field.type != 'many2one' or field.comodel_name != 'res.company':
            return Domain.TRUE
        return Domain('company_id', 'in', [plan.company_id.id, False])

    @api.model
    def _get_view_fields(self, view_type, models):
        if view_type == 'plan':
            # colour, label and popover can use any field of the model
            models[self._name] = list(self._fields.keys())
            return models
        return super()._get_view_fields(view_type, models)

    @api.model
    def _plan_list(self):
        """ Plans of the model the user can open, of the current companies or of none. """
        return self.env['om.web.plan'].search(
            Domain('res_model', '=', self._name)
            & Domain('company_id', 'in', [*self.env.companies.ids, False]))

    @api.model
    def get_plan_view_data(self, domain, plan_id, read_specification, unplaced_limit=UNPLACED_LIMIT):
        """ Return what a floor plan view shows.

        :param domain: search domain: the records on the plan that do not match it are dimmed
        :param int plan_id: plan to show, the first plan of the model when not given or not found
        :param read_specification: web_read specification of the records
        :param int unplaced_limit: records without position listed at most
        :return: dict with ``plans`` (id and name), ``plan`` (id, name, company, image key),
            ``records`` (all records on the plan), ``matching_ids`` (records of the plan matching
            the search), ``unplaced`` and ``unplaced_length`` (records matching the search not
            placed on any plan, that can go on this one)
        """
        plans = self._plan_list()
        plan = plans.filtered(lambda p: p.id == plan_id)[:1] or plans[:1]
        result = {
            'plans': [{'id': p.id, 'name': p.name} for p in plans],
            'plan': False,
            'records': [],
            'matching_ids': [],
            'unplaced': [],
            'unplaced_length': 0,
        }
        if not plan:
            return result
        domain = Domain(domain)
        on_plan = Domain('plan_id', '=', plan.id) & self._plan_company_domain(plan)
        records = self.search(on_plan, limit=PLAN_RECORD_LIMIT)
        matching = self.search(on_plan & domain & Domain('id', 'in', records.ids))
        unplaced_domain = domain & Domain('plan_id', '=', False) & self._plan_company_domain(plan)
        unplaced = self.search(unplaced_domain, limit=unplaced_limit)
        unplaced_length = len(unplaced)
        if unplaced_limit and unplaced_length >= unplaced_limit:
            unplaced_length = self.search_count(unplaced_domain)
        result.update({
            'plan': {
                'id': plan.id,
                'name': plan.name,
                'company_id': plan.company_id.id,
                # changes with the background: the browser loads the image again
                'image_key': f'{plan.id}-{plan.write_date}' if plan.image else False,
            },
            'records': records.web_read(read_specification),
            'matching_ids': matching.ids,
            'unplaced': unplaced.web_read(read_specification),
            'unplaced_length': unplaced_length,
        })
        return result
