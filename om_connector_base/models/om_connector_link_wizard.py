from collections import defaultdict

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

LINK_KINDS = [
    ('customer', 'Customers'),
    ('order', 'Orders'),
    ('invoice', 'Invoices'),
    ('refund', 'Credit Notes'),
]
DEFAULT_LIMIT = 1000


class OmConnectorLinkWizard(models.TransientModel):
    """ Link the records already in Odoo (customers, orders, invoices, credit notes made before the
    connector, or imported another way) to their records in the connected system, so that the
    connector updates them instead of importing them again.

    A dry run lists what the connector finds and how each record matches; only the confirmation
    links the records found once, by creating the links of the connector. Nothing else is written:
    no contact, order or entry is created or changed, nothing is imported. A record already linked is
    left as it is, so running it again links only what is new. A record that matches several Odoo
    records is never linked.

    The connection supplies the search and the matching rules (see the hooks ``_connector_link_*``
    of ``om.connector.backend.mixin``). """
    _name = 'om.connector.link.wizard'
    _description = 'Link Existing Records'

    backend_model = fields.Char(required=True, readonly=True)
    backend_id = fields.Many2oneReference(model_field='backend_model', required=True, readonly=True)
    backend_name = fields.Char(string='Connection', compute='_compute_backend_name')
    available_kinds = fields.Char(compute='_compute_available_kinds')
    link_customer = fields.Boolean(string='Customers', default=True)
    link_order = fields.Boolean(string='Orders', default=True)
    link_invoice = fields.Boolean(string='Invoices', default=True)
    link_refund = fields.Boolean(string='Credit Notes', default=True)
    date_from = fields.Date(string='Created From', help="Only the records created on or after this day. Empty: from "
                                                         "the first one.")
    date_to = fields.Date(string='Created Until', help="Only the records created on or before this day. Empty: up to "
                                                       "today.")
    limit = fields.Integer(string='At Most', default=DEFAULT_LIMIT,
                           help="The dry run reads at most this many records of each kind, the oldest first. For more "
                                "records, check a dry run, then link in the background, or pick a period of creation.")
    state = fields.Selection([('setup', 'Setup'), ('review', 'Dry Run'), ('done', 'Done')], default='setup',
                             required=True)
    line_ids = fields.One2many('om.connector.link.line', 'wizard_id', string='Records')
    summary = fields.Text(readonly=True)
    matched_count = fields.Integer(string='To Link', compute='_compute_counts')
    ambiguous_count = fields.Integer(string='Ambiguous', compute='_compute_counts')
    not_found_count = fields.Integer(string='Not Found', compute='_compute_counts')
    linked_count = fields.Integer(string='Already Linked', compute='_compute_counts')
    done_count = fields.Integer(string='Linked', compute='_compute_counts')
    skipped_count = fields.Integer(string='Skipped', compute='_compute_counts')
    error_count = fields.Integer(string='Errors', compute='_compute_counts')

    @api.depends('backend_model', 'backend_id')
    def _compute_backend_name(self):
        for wizard in self:
            wizard.backend_name = wizard._backend().display_name if wizard.backend_model else False

    @api.depends('backend_model', 'backend_id')
    def _compute_available_kinds(self):
        for wizard in self:
            backend = wizard._backend() if wizard.backend_model else None
            wizard.available_kinds = ','.join(backend._connector_link_kinds()) if backend else ''

    @api.depends('line_ids.status', 'line_ids.to_link')
    def _compute_counts(self):
        for wizard in self:
            counts = defaultdict(int)
            for line in wizard.line_ids:
                counts['matched' if line.status == 'matched' and line.to_link else line.status] += 1
            wizard.matched_count = counts['matched']
            wizard.ambiguous_count = counts['ambiguous']
            wizard.not_found_count = counts['not_found']
            wizard.linked_count = counts['linked']
            wizard.done_count = counts['done']
            wizard.skipped_count = counts['skipped']
            wizard.error_count = counts['error']

    @api.model
    def _action_open(self, backend):
        """ The wizard for ``backend`` (one record of a connection model). """
        backend.ensure_one()
        self._check_rights()
        wizard = self.create({'backend_model': backend._name, 'backend_id': backend.id})
        return wizard._reopen()

    def _reopen(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _("Link Existing Records"),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }

    @api.model
    def _check_rights(self):
        if not self.env.user.has_group('om_connector_base.group_om_connector_manager'):
            raise AccessError(_("Only the administrators of the connectors link existing records."))

    def _backend(self):
        """ The connection, as superuser: the matching reads the contacts, orders and entries of the
        company of the connection, whatever the rights of the user on them. """
        self.ensure_one()
        if self.backend_model not in self.env or not hasattr(self.env[self.backend_model], '_connector_link_kinds'):
            raise UserError(_("%(model)s is not a connection.", model=self.backend_model))
        backend = self.env[self.backend_model].browse(self.backend_id).exists()
        if not backend:
            raise UserError(_("The connection of this wizard does not exist anymore."))
        backend.check_access('write')  # the user may change this connection
        return backend.sudo()

    def _kinds(self):
        self.ensure_one()
        return [kind for kind in self._backend()._connector_link_kinds() if self[f'link_{kind}']]

    def _period(self):
        """ The period of creation, as UTC datetimes (whole days in the timezone of the user). """
        self.ensure_one()
        return self.env['om.connector.link.wizard']._utc_period(self.date_from, self.date_to)

    @api.model
    def _utc_period(self, date_from, date_to):
        def utc(day, end=False):
            if not day:
                return None
            moment = fields.Datetime.to_datetime(day)
            if end:
                moment = moment.replace(hour=23, minute=59, second=59)
            local = fields.Datetime.context_timestamp(self, moment)
            return moment - local.utcoffset() if local.utcoffset() else moment
        return utc(date_from), utc(date_to, end=True)

    # ------------------------------------------------------------------
    # Dry run
    # ------------------------------------------------------------------

    @api.model
    def _match(self, backend, kinds, date_from=None, date_to=None, limit=None):
        """ ``(rows, notes)``: what the connector finds for ``kinds``, each row a dict with ``kind``,
        ``external_id``, ``label``, ``status``, ``reason``, ``record`` (the record to link, for a
        match), ``candidates`` (the Odoo records found) and ``values``. Reads only. """
        rows, notes = [], []
        memo = {}
        for kind in kinds:
            items, total = backend._connector_link_candidates(kind, memo, date_from=date_from, date_to=date_to,
                                                              limit=limit)
            kind_rows = []
            for item in items:
                candidates = item.get('records')
                if candidates is None:
                    candidates = backend.env['res.partner']
                row = {
                    'kind': kind,
                    'external_id': str(item['external_id']),
                    'label': item.get('label') or str(item['external_id']),
                    'reason': item.get('reason') or '',
                    'candidates': candidates,
                    'record': None,
                    'values': item.get('values') or {},
                }
                if item.get('already'):
                    row['status'] = 'linked'
                    row['record'] = candidates[:1]
                elif item.get('conflict'):
                    row['status'] = 'ambiguous'
                elif len(candidates) == 1:
                    row['status'] = 'matched'
                    row['record'] = candidates
                elif candidates:
                    row['status'] = 'ambiguous'
                    row['reason'] = _("%(count)s records match: %(reason)s", count=len(candidates),
                                      reason=row['reason'])
                else:
                    row['status'] = 'not_found'
                kind_rows.append(row)
            # an Odoo record found for two external records is linked to neither
            by_record = defaultdict(list)
            for row in kind_rows:
                if row['status'] == 'matched':
                    by_record[row['record']].append(row)
            for record, same in by_record.items():
                if len(same) > 1:
                    for row in same:
                        row.update(status='ambiguous', record=None, reason=_(
                            "%(record)s also matches %(others)s", record=record.display_name,
                            others=', '.join(r['label'] for r in same if r is not row)))
            memo[kind] = {row['external_id']: row['record'] for row in kind_rows
                          if row['status'] in ('matched', 'linked') and row['record']}
            rows += kind_rows
            label = dict(self._kind_selection()).get(kind, kind)
            if total is not None and total > len(items):
                notes.append(_("%(kind)s: %(read)s of %(total)s read.", kind=label, read=len(items), total=total))
            else:
                notes.append(_("%(kind)s: %(read)s read.", kind=label, read=len(items)))
        return rows, notes

    @api.model
    def _depends_met(self, values, linked):
        """ A record matched through another one of the same run (``values['depends_on']``: ``[kind,
        external ID]``, e.g. an invoice through its order) is linked only once that one is. """
        depends = (values or {}).get('depends_on')
        return not depends or tuple(depends) in linked

    @api.model
    def _bind(self, backend, kind, external_id, record, values):
        """ Link ``record`` with the hook of the connection; a linked sale order becomes update only:
        the connector never makes its invoices, payments, credit notes, returns or deliveries (they
        may be in Odoo already, e.g. after a migration). """
        backend._connector_link_bind(kind, external_id, record, values)
        if kind == 'order' and record._name == 'sale.order' and not record.connector_update_only:
            record.connector_update_only = True

    @api.model
    def _kind_selection(self):
        return self.env['om.connector.link.line']._fields['kind']._description_selection(self.env)

    def action_dry_run(self):
        self.ensure_one()
        self._check_rights()
        kinds = self._kinds()
        if not kinds:
            raise UserError(_("Choose what to link."))
        backend = self._backend()
        date_from, date_to = self._period()
        rows, notes = self._match(backend, kinds, date_from, date_to, limit=self.limit or None)
        self.line_ids.unlink()
        self.env['om.connector.link.line'].create([{
            'wizard_id': self.id,
            'kind': row['kind'],
            'external_id': row['external_id'],
            'external_label': row['label'],
            'status': row['status'],
            'reason': row['reason'],
            'record_model': row['record']._name if row['record'] else False,
            'record_id': row['record'].id if row['record'] else False,
            'record_name': row['record'].display_name if row['record'] else False,
            'candidate_names': ', '.join(row['candidates'][:5].mapped('display_name')) if row['status'] == 'ambiguous'
            and row['candidates'] else False,
            'to_link': row['status'] == 'matched',
            'values': row['values'],
        } for row in rows])
        self.write({'state': 'review', 'summary': '\n'.join(notes)})
        return self._reopen()

    def action_back(self):
        self.ensure_one()
        self.line_ids.unlink()
        self.write({'state': 'setup', 'summary': False})
        return self._reopen()

    # ------------------------------------------------------------------
    # Link
    # ------------------------------------------------------------------

    def action_confirm(self):
        """ Link the records of the dry run ticked To Link, and nothing else. """
        self.ensure_one()
        self._check_rights()
        backend = self._backend()
        linked = {(line.kind, line.external_id) for line in self.line_ids if line.status == 'linked'}
        for line in self.line_ids.filtered(lambda l: l.status == 'matched' and l.to_link):
            record = line._record()
            if not record:
                line.write({'status': 'error', 'reason': _("The Odoo record does not exist anymore.")})
                continue
            if not self._depends_met(line.values, linked):
                line.write({'status': 'skipped', 'reason': _("Not linked: the record it belongs to is not linked.")})
                continue
            try:
                with self.env.cr.savepoint():
                    self._bind(backend, line.kind, line.external_id, record, line.values or {})
            except (UserError, ValueError) as e:
                line.write({'status': 'error', 'reason': str(e)})
            else:
                line.status = 'done'
                linked.add((line.kind, line.external_id))
        self.state = 'done'
        return self._reopen()

    def action_link_in_background(self):
        """ The same matching for all the records (no limit), linking what matches once, in a job. """
        self.ensure_one()
        self._check_rights()
        kinds = self._kinds()
        if not kinds:
            raise UserError(_("Choose what to link."))
        backend = self._backend()
        job = backend._connector_enqueue_once(
            '_connector_job_link_records',
            {'kinds': kinds, 'date_from': str(self.date_from or ''), 'date_to': str(self.date_to or ''),
             'tz': self.env.context.get('tz') or self.env.user.tz or 'UTC'},
            model_name=self._name, name=_("Link existing records"), priority=40, max_attempts=1)
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {'message': _("The records are being linked: follow it in Jobs (%(job)s).", job=job.name),
                       'type': 'info', 'next': {'type': 'ir.actions.act_window_close'}},
        }

    @api.model
    def _connector_job_link_records(self, job):
        """ Link the records that match once, for all the records of the period. """
        payload = job.payload or {}
        backend = job.backend.sudo()
        wizard = self.with_context(tz=payload.get('tz') or 'UTC')
        date_from, date_to = wizard._utc_period(payload.get('date_from') or None, payload.get('date_to') or None)
        rows, notes = wizard._match(backend, payload.get('kinds') or [], date_from, date_to)
        counts = defaultdict(int)
        linked = {(row['kind'], row['external_id']) for row in rows if row['status'] == 'linked'}
        for row in rows:
            if row['status'] != 'matched':
                counts[row['status']] += 1
                continue
            if not self._depends_met(row['values'], linked):
                counts['skipped'] += 1
                continue
            try:
                with self.env.cr.savepoint():
                    self._bind(backend, row['kind'], row['external_id'], row['record'], row['values'])
            except (UserError, ValueError):
                counts['error'] += 1
            else:
                counts['done'] += 1
                linked.add((row['kind'], row['external_id']))
        result = _("%(done)s linked, %(linked)s already linked, %(ambiguous)s ambiguous (not linked), "
                   "%(not_found)s not found, %(skipped)s skipped, %(error)s error(s)", done=counts['done'],
                   linked=counts['linked'], ambiguous=counts['ambiguous'], not_found=counts['not_found'],
                   skipped=counts['skipped'], error=counts['error'])
        if hasattr(backend, 'message_post'):
            backend.message_post(body=_("Link Existing Records: %(result)s.", result=result) + '\n' + '\n'.join(notes))
        return result


class OmConnectorLinkLine(models.TransientModel):
    _name = 'om.connector.link.line'
    _description = 'Link Existing Records: Record'
    _order = 'id'

    wizard_id = fields.Many2one('om.connector.link.wizard', required=True, ondelete='cascade', index=True)
    kind = fields.Selection(LINK_KINDS, required=True, readonly=True)
    external_id = fields.Char(string='External ID', required=True, readonly=True)
    external_label = fields.Char(string='In the Shop', readonly=True)
    status = fields.Selection([
        ('matched', 'To Link'),
        ('ambiguous', 'Ambiguous'),
        ('not_found', 'Not Found'),
        ('linked', 'Already Linked'),
        ('done', 'Linked'),
        ('skipped', 'Skipped'),
        ('error', 'Error'),
    ], required=True, readonly=True)
    reason = fields.Char(readonly=True)
    record_model = fields.Char(readonly=True)
    record_id = fields.Many2oneReference(model_field='record_model', readonly=True)
    record_name = fields.Char(string='In Odoo', readonly=True)
    candidate_names = fields.Char(string='Candidates', readonly=True)
    to_link = fields.Boolean(string='Link')
    values = fields.Json(readonly=True)

    def _record(self):
        self.ensure_one()
        if not self.record_model or self.record_model not in self.env or not self.record_id:
            return None
        return self.env[self.record_model].sudo().browse(self.record_id).exists()
