import logging

from odoo import api, models
from odoo.fields import Domain
from odoo.sql_db import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

_logger = logging.getLogger(__name__)

BATCH = 1000
MAX_TRIES = 3


class StockRule(models.Model):
    _inherit = 'stock.rule'

    @api.model
    def _run_scheduler_tasks(self, use_new_cursor=False, company_id=False):
        self._om_reservation_run(use_new_cursor=use_new_cursor, company_id=company_id)
        return super()._run_scheduler_tasks(use_new_cursor=use_new_cursor, company_id=company_id)

    @api.model
    def _om_reservation_run(self, use_new_cursor=False, company_id=False):
        """ The scheduler reserves by date and by blocks of moves. Where the stock is shared by priority or in
        proportion, the orders that wait for the same product have to be looked at together, so they come first.
        """
        warehouses = self.env['stock.warehouse'].sudo().search([
            ('company_id', '=?', company_id), ('om_reservation_sharing', '!=', 'first'),
        ])
        if not warehouses:
            return
        moves = self.env['stock.move'].sudo().search(
            Domain(self._get_moves_to_assign_domain(company_id))
            & Domain('location_id', 'child_of', warehouses.lot_stock_id.ids),
            order='priority desc, date asc, id asc')
        batch, batches = self.env['stock.move'], []
        for group in moves.grouped('product_id').values():
            batch += group
            if len(batch) >= BATCH:
                batches.append(batch)
                batch = self.env['stock.move']
        for waiting in [*batches, batch]:
            self._om_reservation_assign(waiting, use_new_cursor)

    @api.model
    def _om_reservation_assign(self, moves, use_new_cursor):
        for attempt in range(1, MAX_TRIES + 1):
            try:
                moves.exists()._action_assign()
                if use_new_cursor:
                    self.env.cr.commit()  # pylint: disable=invalid-commit
                return
            except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
                if not use_new_cursor or attempt == MAX_TRIES:
                    raise
                self.env.cr.rollback()
                _logger.info("Stock changed during the reservation, trying again")
