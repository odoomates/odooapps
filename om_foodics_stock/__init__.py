from . import models

JOB_METHODS = ['_connector_job_import_inventory', '_connector_job_import_stock', '_connector_job_stock_levels']


def uninstall_hook(env):
    """ The inventory jobs to do and the daily stock sync cannot run without the app: removed. The
    products, warehouses and stock moves stay. """
    if 'om.connector.job' in env:
        env['om.connector.job'].sudo().search([
            ('backend_model', '=', 'om.foodics.backend'), ('method_name', 'in', JOB_METHODS),
            ('state', '=', 'pending')]).unlink()
    if 'om.connector.sync' in env:
        env['om.connector.sync'].sudo().search([
            ('backend_model', '=', 'om.foodics.backend'), ('key', '=', 'stock')]).unlink()
