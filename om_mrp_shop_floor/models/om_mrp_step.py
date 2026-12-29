import math

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import is_html_empty


class OmMrpStepMixin(models.AbstractModel):
    _name = 'om.mrp.step.mixin'
    _description = "Instruction Step"
    _order = 'sequence, id'

    name = fields.Char(string='Title', required=True)
    sequence = fields.Integer(default=10)
    kind = fields.Selection([
        ('info', 'Read only'),
        ('tick', 'Tick'),
        ('number', 'Number'),
        ('text', 'Text'),
    ], string='To Record', required=True, default='info', help="What the operator records on the step.")
    is_required = fields.Boolean(
        string='Required', default=True,
        help="The work order cannot be finished before the step is recorded.")
    unit = fields.Char(help="Shown next to the number, for example mm or bar.")
    note = fields.Html(string='Instructions')
    image = fields.Image(string='Picture', max_width=1920, max_height=1920)
    document = fields.Binary(string='PDF', attachment=True)
    document_name = fields.Char(string='PDF Name')

    @api.model
    def _step_fields(self):
        return ['name', 'sequence', 'kind', 'is_required', 'unit', 'note', 'image', 'document', 'document_name']


class OmMrpOperationStep(models.Model):
    _name = 'om.mrp.operation.step'
    _inherit = 'om.mrp.step.mixin'
    _description = "Operation Step"

    operation_id = fields.Many2one(
        'mrp.routing.workcenter', required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one(related='operation_id.company_id')


class OmMrpWorkorderStep(models.Model):
    _name = 'om.mrp.workorder.step'
    _inherit = 'om.mrp.step.mixin'
    _description = "Work Order Step"

    workorder_id = fields.Many2one(
        'mrp.workorder', string='Work Order', required=True, index=True, ondelete='cascade')
    company_id = fields.Many2one(related='workorder_id.company_id')
    is_done = fields.Boolean(string='Done')
    value_number = fields.Float(string='Number', digits=(16, 4))
    value_text = fields.Char(string='Answer')
    done_uid = fields.Many2one('res.users', string='Recorded By', readonly=True)
    done_date = fields.Datetime(string='Recorded On', readonly=True)

    def _missing_steps(self):
        return self.filtered(lambda step: step.is_required and step.kind != 'info' and not step.is_done)

    def _record(self, value):
        """ Record the tick, number or text of the step; an empty value clears it. """
        self.ensure_one()
        if self.workorder_id.state in ('done', 'cancel'):
            raise UserError(self.env._("The work order %s is already finished.", self.workorder_id.name))
        vals = {'is_done': bool(value), 'value_number': 0.0, 'value_text': False}
        if self.kind == 'info':
            raise UserError(self.env._("There is nothing to record on the step %s.", self.name))
        if self.kind == 'number':
            text = str(value if value not in (None, False) else '').replace(',', '.').strip()
            try:
                vals['value_number'] = float(text) if text else 0.0
            except ValueError:
                vals['value_number'] = math.nan
            if not math.isfinite(vals['value_number']):
                raise UserError(self.env._("Enter a number for the step %s.", self.name))
            vals['is_done'] = bool(text)
        elif self.kind == 'text':
            vals['value_text'] = (value or '').strip()
            vals['is_done'] = bool(vals['value_text'])
        vals.update(self._record_author(vals['is_done']))
        self.write(vals)

    def _record_author(self, is_done):
        return {
            'done_uid': self.env.uid if is_done else False,
            'done_date': fields.Datetime.now() if is_done else False,
        }

    def _shop_floor_data(self):
        self.ensure_one()
        return {
            'id': self.id,
            'name': self.name,
            'kind': self.kind,
            'required': self.is_required and self.kind != 'info',
            'unit': self.unit or '',
            'note': '' if is_html_empty(self.note) else self.note,
            'image': f'/web/image/om.mrp.workorder.step/{self.id}/image' if self.image else '',
            'document': f'/web/content/om.mrp.workorder.step/{self.id}/document' if self.document else '',
            'done': self.is_done,
            'value': self.value_number if self.kind == 'number' else self.value_text or '',
        }
