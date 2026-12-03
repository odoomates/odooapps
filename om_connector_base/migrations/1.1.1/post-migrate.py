def migrate(cr, version):
    _job_attempts(cr)
    _fiscal_rules(cr)


def _fiscal_rules(cr):
    """ The fiscal rules made before the conditions on the customer apply to any customer, as they did:
    their new field Customer is "Any Customer" (the default; set here for the rows the update left
    empty). Their states and zip range start empty (all); "Override the Customer's Position" is set by pre-migrate.
    Run again, it changes nothing. """
    cr.execute("UPDATE om_connector_fiscal_rule SET vat_required = 'any' WHERE vat_required IS NULL")


def _job_attempts(cr):
    """ The jobs run before the attempts log get one line: their last run (its result and error), on
    the date they were done or last changed. Jobs never run (or cancelled) get none. Run once per job:
    a job with a line already is left alone. The new fields of the jobs (data received, process the
    stored data) start empty: the jobs work as before, failed ones can be tried again. """
    cr.execute("""
        INSERT INTO om_connector_job_attempt (job_id, company_id, date_start, result, error, traceback, stored_data,
                                              create_uid, write_uid, create_date, write_date)
        SELECT job.id, job.company_id, COALESCE(job.date_done, job.write_date, job.create_date),
               CASE job.state WHEN 'done' THEN 'done' WHEN 'failed' THEN 'failed' ELSE 'retry' END,
               LEFT(job.error, 2000),
               CASE WHEN job.error LIKE 'Traceback%' THEN RIGHT(job.error, 4000) END,
               FALSE, 1, 1, NOW() AT TIME ZONE 'UTC', NOW() AT TIME ZONE 'UTC'
          FROM om_connector_job job
         WHERE job.attempts > 0
           AND job.state IN ('done', 'failed', 'pending')
           AND NOT EXISTS (SELECT 1 FROM om_connector_job_attempt line WHERE line.job_id = job.id)
    """)
