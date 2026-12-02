from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """ The connector and the kind of the jobs queued before they existed, and the reason of the jobs
    failed before: computed at the end of the update, once the connectors that tell them are loaded. """
    env = api.Environment(cr, SUPERUSER_ID, {})
    Job = env['om.connector.job']
    jobs = Job.search([])
    for name in ('connector', 'kind'):
        env.add_to_compute(Job._fields[name], jobs)
    jobs.flush_recordset(['connector', 'kind'])
    for job in jobs.filtered(lambda j: j.state == 'failed' and not j.problem):
        job.problem = job._problem_of(job.error)
