import time

# how long one run of a connector cron works before it lets the scheduler run it again
CRON_RUN_SECONDS = 10


def cron_deadline():
    """ The context of a cron run that works for CRON_RUN_SECONDS. """
    return {'om_connector_cron_end': time.monotonic() + CRON_RUN_SECONDS}


def commit_progress(env, processed, remaining):
    """ Commit the work done so far in a cron run and tell the scheduler how much is left: it runs the
    cron again while some remains. Returns the seconds left to this run (0: stop now). Outside a cron
    run, only commits. """
    progress = env['ir.cron.progress'].sudo().browse(env.context.get('ir_cron_progress_id'))
    if not progress:
        env.cr.commit()  # pylint: disable=invalid-commit
        return float('inf')
    progress.write({'done': progress.done + processed, 'remaining': remaining})
    env.cr.commit()  # pylint: disable=invalid-commit
    return max(env.context.get('om_connector_cron_end', float('inf')) - time.monotonic(), 0)
