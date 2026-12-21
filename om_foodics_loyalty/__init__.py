from . import models

JOB_METHODS = ['_connector_job_import_loyalty', '_connector_job_reset_loyalty']


def uninstall_hook(env):
    """ The loyalty jobs to do cannot run without the app: removed. The programs and cards stay. """
    if 'om.connector.job' in env:
        env['om.connector.job'].sudo().search([
            ('backend_model', '=', 'om.foodics.backend'), ('method_name', 'in', JOB_METHODS),
            ('state', '=', 'pending')]).unlink()
