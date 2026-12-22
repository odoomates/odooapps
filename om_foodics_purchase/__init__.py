from . import models

JOB_METHODS = ['_connector_job_import_purchases']


def uninstall_hook(env):
    """ The purchase jobs to do and the daily purchase sync cannot run without the app: removed. The
    vendors and purchase orders stay. """
    if 'om.connector.job' in env:
        env['om.connector.job'].sudo().search([
            ('backend_model', '=', 'om.foodics.backend'), ('method_name', 'in', JOB_METHODS),
            ('state', '=', 'pending')]).unlink()
    if 'om.connector.sync' in env:
        env['om.connector.sync'].sudo().search([
            ('backend_model', '=', 'om.foodics.backend'), ('key', '=', 'purchases')]).unlink()
