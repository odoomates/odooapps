from . import controllers
from . import models


def uninstall_hook(env):
    """ The jobs, scheduled syncs and mismatches of the Foodics accounts are records of the connector
    engine: removed with the app. The Odoo records the app made (products, contacts, points of sale,
    sessions, orders, entries) stay. """
    domain = [('backend_model', '=', 'om.foodics.backend')]
    for model in ('om.connector.job', 'om.connector.sync', 'om.connector.mismatch'):
        if model in env:
            env[model].sudo().with_context(active_test=False).search(domain).unlink()
