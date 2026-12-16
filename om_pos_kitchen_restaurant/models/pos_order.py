from odoo import api, fields, models


class OmPosKitchenTicket(models.Model):
    _inherit = 'om.pos.kitchen.ticket'

    table = fields.Char()
    floor = fields.Char()
    guests = fields.Integer()

    def _display_label(self):
        if self.table:
            return self.env._("Table %s", self.table)
        return super()._display_label()

    def _ticket_data(self):
        return {**super()._ticket_data(), 'floor': self.floor or '', 'guests': self.guests}


class PosOrder(models.Model):
    _inherit = 'pos.order'

    @api.model
    def _om_kitchen_header_fields(self):
        return super()._om_kitchen_header_fields() | {'table_id', 'customer_count'}

    def _om_kitchen_ticket_vals(self):
        return {
            **super()._om_kitchen_ticket_vals(),
            'table': str(self.table_id.table_number) if self.table_id else False,
            'floor': self.table_id.floor_id.name or False,
            'guests': self.customer_count,
        }

    @api.model
    def _om_kitchen_course_vals(self, line):
        course = line.course_id or line.combo_parent_id.course_id
        if not course:
            return super()._om_kitchen_course_vals(line)
        return {
            'course': course.name,
            'course_sequence': course.index,
            # what is not fired when the order is paid is not served later: it has to be made
            'on_hold': not course.fired and line.order_id.state == 'draft',
        }
