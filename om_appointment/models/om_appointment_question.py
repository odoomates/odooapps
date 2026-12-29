from odoo import api, fields, models
from odoo.exceptions import ValidationError

MAX_LENGTH = {'char': 200, 'text': 4000}


class OmAppointmentQuestion(models.Model):
    _name = 'om.appointment.question'
    _description = "Appointment Question"
    _order = 'sequence, id'

    type_id = fields.Many2one('om.appointment.type', required=True, index=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    name = fields.Char(string="Question", required=True, translate=True)
    question_type = fields.Selection(
        [
            ('char', "Short text"),
            ('text', "Long text"),
            ('select', "One choice"),
            ('checkbox', "Several choices"),
        ],
        string="Answer Type",
        required=True,
        default='char',
    )
    choices = fields.Text(translate=True, help="One choice per line.")
    placeholder = fields.Char(translate=True)
    required = fields.Boolean()

    @api.constrains('question_type', 'choices')
    def _check_choices(self):
        for question in self:
            if question.question_type in ('select', 'checkbox') and not question._get_choices():
                raise ValidationError(self.env._("Add the choices of the question %s, one per line.", question.name))

    def write(self, vals):
        if vals.get('type_id'):
            self.env['om.appointment.type'].browse(vals['type_id']).check_access('write')
        return super().write(vals)

    def _get_choices(self):
        self.ensure_one()
        return list(dict.fromkeys(line.strip() for line in (self.choices or '').splitlines() if line.strip()))

    def _read_answer(self, values):
        """Check what was sent for this question.

        :param list values: the raw values of the form
        :return: the answer as text, and an error message or ``False``
        """
        self.ensure_one()
        values = [value.strip() for value in values if value and value.strip()]
        if self.question_type in MAX_LENGTH:
            answer = values[0][: MAX_LENGTH[self.question_type]] if values else ''
        else:
            choices = self._get_choices()
            if any(value not in choices for value in values):
                return '', self.env._("Choose one of the answers.")
            if self.question_type == 'select':
                values = values[:1]
            answer = ', '.join(value for value in choices if value in values)
        if self.required and not answer:
            return '', self.env._("This answer is needed.")
        return answer, False


class OmAppointmentAnswer(models.Model):
    _name = 'om.appointment.answer'
    _description = "Appointment Answer"
    _order = 'id'

    booking_id = fields.Many2one('om.appointment.booking', required=True, index=True, ondelete='cascade')
    question_id = fields.Many2one('om.appointment.question', string="Question Asked", ondelete='set null')
    # the question as the customer read it, kept when the question changes later
    name = fields.Char(string="Question", required=True)
    value = fields.Text(string="Answer")

    def write(self, vals):
        if vals.get('booking_id'):
            self.env['om.appointment.booking'].browse(vals['booking_id']).check_access('write')
        return super().write(vals)
