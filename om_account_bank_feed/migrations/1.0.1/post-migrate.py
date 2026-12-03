from odoo.tools import SQL


def migrate(cr, version):
    """ The databases of an earlier version: the deferred debit card settings of the journals start at their
    defaults (no card settled, suggest only, no tolerance, a window of 10 days) and the logs count no linked
    transaction. Idempotent: only empty values are set. """
    cr.execute(SQL(
        "UPDATE account_journal SET bank_feed_settlement_mode = 'suggest' WHERE bank_feed_settlement_mode IS NULL"))
    cr.execute(SQL(
        "UPDATE account_journal SET bank_feed_settlement_tolerance = 0 WHERE bank_feed_settlement_tolerance IS NULL"))
    cr.execute(SQL(
        "UPDATE account_journal SET bank_feed_settlement_days = 10 WHERE bank_feed_settlement_days IS NULL"))
    cr.execute(SQL("UPDATE bank_feed_log SET linked_count = 0 WHERE linked_count IS NULL"))
