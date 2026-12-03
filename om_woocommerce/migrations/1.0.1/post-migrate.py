from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """ The scheduled syncs of the WooCommerce stores move to the Sync Schedule of each store, run by the
    scheduled action of the connector engine: each store keeps the timings of the scheduled actions of
    the connector (interval, next run, also when changed by hand; one that was off turns its sync off),
    which are then turned off. Done once (see om.connector.sync._connector_take_over). """
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['om.connector.sync']._connector_take_over('om.woocommerce.store')
