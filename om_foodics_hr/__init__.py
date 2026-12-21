from . import models

JOB_METHODS = ['_connector_job_import_staff']


def uninstall_hook(env):
    """ The staff jobs to do cannot run without the app: removed. The employees stay. """
    if 'om.connector.job' in env:
        env['om.connector.job'].sudo().search([
            ('backend_model', '=', 'om.foodics.backend'), ('method_name', 'in', JOB_METHODS),
            ('state', '=', 'pending')]).unlink()
