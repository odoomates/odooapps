from . import models


def _keep_plans_of_running_orders(env):
    """The running orders have no plan kept at their confirmation: keep it as it is at the installation."""
    env['mrp.production'].with_context(active_test=False).search([
        ('state', 'in', ('confirmed', 'progress', 'to_close')),
    ])._om_keep_cost_plan(basis='installed')
