from odoo import fields, models
from odoo.tools import SQL


class OmPosKitchenReport(models.Model):
    """ The dishes that were ready, with their time. """
    _name = 'om.pos.kitchen.report'
    _description = "Kitchen Speed"
    _auto = False
    _rec_name = 'product_id'
    _order = 'ready_date desc, id desc'

    ready_date = fields.Datetime(string="Ready On", readonly=True)
    hour = fields.Integer(string="Hour of the Day", readonly=True, aggregator=None)
    screen_id = fields.Many2one('om.pos.kitchen.screen', readonly=True)
    company_id = fields.Many2one('res.company', readonly=True)
    config_id = fields.Many2one('pos.config', string="Point of Sale", readonly=True)
    ticket_id = fields.Many2one('om.pos.kitchen.ticket', string="Order", readonly=True)
    product_id = fields.Many2one('product.product', readonly=True)
    category_id = fields.Many2one('pos.category', readonly=True)
    quantity = fields.Float(string="Dishes", readonly=True)
    minutes = fields.Float(string="Average Minutes to Ready", readonly=True, aggregator='avg')
    slowest = fields.Float(string="Slowest Minutes to Ready", readonly=True, aggregator='max')
    late = fields.Float(string="Late Share", readonly=True, aggregator='avg')

    _depends = {
        'om.pos.kitchen.line': [
            'category_id', 'company_id', 'is_late', 'is_timed', 'product_id', 'quantity', 'ready_date',
            'ready_minutes', 'screen_id', 'ticket_id',
        ],
        'om.pos.kitchen.ticket': ['config_id'],
    }

    @property
    def _table_sql(self):
        return SQL(
            """(
                SELECT line.id, line.ready_date, line.screen_id, line.company_id, ticket.config_id, line.ticket_id,
                       line.product_id, line.category_id, line.quantity,
                       EXTRACT(HOUR FROM line.ready_date AT TIME ZONE 'UTC' AT TIME ZONE %(tz)s)::int AS hour,
                       CASE WHEN line.is_timed THEN line.ready_minutes END AS minutes,
                       CASE WHEN line.is_timed THEN line.ready_minutes END AS slowest,
                       CASE WHEN line.is_late THEN 1.0 ELSE 0.0 END AS late
                  FROM om_pos_kitchen_line line
                  JOIN om_pos_kitchen_ticket ticket ON ticket.id = line.ticket_id
                 WHERE line.ready_date IS NOT NULL AND line.quantity > 0
            )""",
            tz=str(self.env.tz), to_flush=super()._table_sql._sql_tuple[2])


class OmPosKitchenStageReport(models.Model):
    """ The time the dishes spent in each stage. """
    _name = 'om.pos.kitchen.stage.report'
    _description = "Kitchen Speed by Stage"
    _auto = False
    _rec_name = 'product_id'
    _order = 'ready_date desc, id desc'

    ready_date = fields.Datetime(string="Ready On", readonly=True)
    screen_id = fields.Many2one('om.pos.kitchen.screen', readonly=True)
    company_id = fields.Many2one('res.company', readonly=True)
    stage_id = fields.Many2one('om.pos.kitchen.stage', readonly=True)
    product_id = fields.Many2one('product.product', readonly=True)
    category_id = fields.Many2one('pos.category', readonly=True)
    minutes = fields.Float(string="Average Minutes", readonly=True, aggregator='avg')

    _depends = {
        'om.pos.kitchen.line': [
            'category_id', 'company_id', 'is_timed', 'product_id', 'quantity', 'ready_date', 'screen_id',
            'stage_minutes',
        ],
    }

    @property
    def _table_sql(self):
        return SQL(
            """(
                SELECT line.id::bigint * 1048576 + stage.id AS id, line.ready_date, line.screen_id, line.company_id,
                       stage.id AS stage_id, line.product_id, line.category_id, minutes.value::float AS minutes
                  FROM om_pos_kitchen_line line
            CROSS JOIN LATERAL jsonb_each_text(line.stage_minutes) minutes
                  JOIN om_pos_kitchen_stage stage ON stage.id = minutes.key::int
                 WHERE line.ready_date IS NOT NULL AND line.quantity > 0 AND line.is_timed
                       AND line.stage_minutes IS NOT NULL
            )""",
            to_flush=super()._table_sql._sql_tuple[2])
