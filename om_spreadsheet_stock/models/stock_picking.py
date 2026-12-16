from odoo import api, fields, models
from odoo.tools import SQL


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    # Not stored: the dashboard and the analysis views read them in SQL, nothing is written on the transfers
    om_on_time = fields.Float(
        string='On Time (%)', compute='_compute_om_on_time', compute_sql='_compute_sql_om_on_time',
        compute_sudo=True, aggregator='avg',
        help='100 for a transfer done on or before the day it was due, 0 for one done later. The due day is the '
             'deadline, or the scheduled date of a transfer without deadline, in your time zone. Transfers that are '
             'not done are left out of the averages.')
    om_done_by_id = fields.Many2one(
        'res.users', string='Done By', compute='_compute_om_done_by_id', compute_sql='_compute_sql_om_done_by_id',
        compute_sudo=True,
        help='The user who validated the transfer, or its responsible when the validation left no message.')

    @api.depends('state', 'date_done', 'date_deadline', 'scheduled_date')
    @api.depends_context('tz', 'uid')
    def _compute_om_on_time(self):
        def day(value):
            return fields.Datetime.context_timestamp(self, value).date()

        for picking in self:
            due = picking.date_deadline or picking.scheduled_date
            picking.om_on_time = 100.0 if (
                picking.state == 'done' and picking.date_done and due and day(picking.date_done) <= day(due)
            ) else 0.0

    def _compute_sql_om_on_time(self, table):
        def day(value):
            return SQL("timezone(%s, timezone('UTC', %s))::date", str(self.env.tz), value)

        return SQL(
            "(CASE WHEN %s = 'done' THEN CASE WHEN %s <= %s THEN 100.0 ELSE 0.0 END END)",
            table.state, day(table.date_done),
            day(SQL("COALESCE(%s, %s)", table.date_deadline, table.scheduled_date)),
        )

    @api.depends('state', 'user_id')
    def _compute_om_done_by_id(self):
        subtype_id = self.env['ir.model.data']._xmlid_to_res_id('stock.mt_picking_state')
        messages = self.env['mail.message'].search([
            ('model', '=', self._name), ('res_id', 'in', self.ids),
            ('message_type', '=', 'tracking'), ('subtype_id', '=', subtype_id),
        ], order='id desc')
        users = {message.res_id: message.create_uid for message in messages}
        for picking in self:
            user = picking.state == 'done' and (users.get(picking.id) or picking.user_id)
            picking.om_done_by_id = user or False

    def _compute_sql_om_done_by_id(self, table):
        # the change to Done is the only change of status of a done transfer that is logged with this subtype
        return SQL(
            """(CASE WHEN %(state)s = 'done' THEN COALESCE((
                SELECT message.create_uid
                  FROM mail_message message
                 WHERE message.model = 'stock.picking'
                   AND message.res_id = %(id)s
                   AND message.message_type = 'tracking'
                   AND message.subtype_id = %(subtype_id)s
              ORDER BY message.id
                 LIMIT 1
            ), %(user_id)s) END)""",
            state=table.state, id=table.id, user_id=table.user_id,
            subtype_id=self.env['ir.model.data']._xmlid_to_res_id('stock.mt_picking_state') or None,
        )
