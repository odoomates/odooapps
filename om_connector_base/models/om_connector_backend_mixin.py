from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_round


class OmConnectorBackendMixin(models.AbstractModel):
    """ A connection to an external system: a Shopify store, a WooCommerce site, a marketplace
    account… Its jobs are queued with ``_connector_enqueue`` and shown from its form. """
    _name = 'om.connector.backend.mixin'
    _description = 'Connector Connection'

    connector_job_todo_count = fields.Integer(string='Jobs To Do', compute='_compute_connector_job_counts')
    connector_job_failed_count = fields.Integer(string='Failed Jobs', compute='_compute_connector_job_counts')
    partner_ref_prefix = fields.Char(
        string='Customer Reference Prefix',
        help="The imported customers get as Reference this prefix and their ID in the shop (e.g. MAG- gives "
             "MAG-4273), and their addresses <reference>-CONTACT, -CONTACT-2… A reference already set is kept. "
             "Empty: no reference.")
    partner_category_ids = fields.Many2many(
        'res.partner.category', string='Customer Tags',
        help="Added to the contacts of the customers the imports create or link for the first time; never removed.")
    connector_sync_ids = fields.One2many('om.connector.sync', 'backend_id', string='Sync Schedule')

    @api.model_create_multi
    def create(self, vals_list):
        backends = super().create(vals_list)
        self.env['om.connector.sync']._connector_ensure(backends)
        return backends

    # ------------------------------------------------------------------
    # Set up a connection, scheduled syncs, data received
    # ------------------------------------------------------------------

    @api.model
    def _connector_setup_action(self):
        """ The action of the guided wizard that connects a new connection (Connect a Store), or
        None: the form of a new connection. """
        return None

    @api.model
    def action_connector_setup(self):
        """ Set up a new connection: the guided wizard of the connector (the button of the empty list
        of connections, and its New button). """
        action = self._connector_setup_action()
        if action:
            return action
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'current'}

    @api.model
    def _connector_syncs(self):
        """ The scheduled syncs of the connections of this connector, in their order: a list of dicts

        - ``key``: the name of the sync, e.g. ``orders``,
        - ``label``: what the user sees, e.g. "Import the new orders",
        - ``method``: the method of the connection that runs the sync once for it (it checks itself
          whether the connection is connected),
        - ``field``: the boolean setting of the connection that turns the sync on,
        - ``interval_number``, ``interval_type``: the default timing,
        - ``cron``: the xml id of the scheduled action of the connector that ran the sync before the
          engine, whose timings the connections keep when the connector is updated.

        One line per connection and sync (``om.connector.sync``) gives its timing; one scheduled
        action of the engine runs the syncs that are due. None by default. """
        return []

    def _connector_receive(self, kind, ident, fetch, reference=None, data=None):
        """ The data of the record ``ident`` of ``kind`` read from the shop by ``fetch()``, kept on the
        job running: see ``om.connector.job._connector_receive``. """
        return self.env['om.connector.job']._connector_receive(kind, ident, fetch, reference=reference, data=data)

    def _compute_connector_job_counts(self):
        counts = {
            (backend_id, state): count
            for backend_id, state, count in self.env['om.connector.job'].sudo()._read_group(
                [('backend_model', '=', self._name), ('backend_id', 'in', self.ids),
                 ('state', 'in', ('pending', 'failed'))],
                ['backend_id', 'state'], ['__count'])
        }
        for backend in self:
            backend.connector_job_todo_count = counts.get((backend.id, 'pending'), 0)
            backend.connector_job_failed_count = counts.get((backend.id, 'failed'), 0)

    def _connector_enqueue(self, method_name, payload=None, **kwargs):
        """ Queue ``method_name`` (on this model, or on ``model_name``) for this connection.
        See ``om.connector.job._enqueue`` for the options. """
        self.ensure_one()
        return self.env['om.connector.job']._enqueue(self, method_name, payload, **kwargs)

    def _connector_enqueue_once(self, method_name, payload=None, **kwargs):
        """ Queue ``method_name`` unless a job of this method is already to do for this connection:
        for the scheduled work (fetch the new orders…), which must not pile up. """
        self.ensure_one()
        pending = self.env['om.connector.job'].sudo().search(
            self._connector_job_domain() + [('method_name', '=', method_name), ('state', '=', 'pending')], limit=1)
        return pending or self._connector_enqueue(method_name, payload, **kwargs)

    def _connector_job_failed(self, job):
        """ Called when ``job`` of this connection fails for good. """

    # ------------------------------------------------------------------
    # Link existing records (the Link Existing Records wizard)
    # ------------------------------------------------------------------

    def _connector_link_kinds(self):
        """ The kinds of records this connection links to existing Odoo records, in the order they
        are matched (an invoice after its order): keys of ``om.connector.link.line.kind``
        (``customer``, ``order``, ``invoice``, ``refund``). None by default. """
        return []

    def _connector_link_candidates(self, kind, memo, date_from=None, date_to=None, limit=None):
        """ Search the records of ``kind`` in the external system and match them to Odoo records,
        writing nothing. Gives ``(items, total)``: ``total`` the number of records in the system (or
        None), ``items`` a list of dicts with

        - ``external_id`` and ``label`` (what the user sees, e.g. the order number),
        - ``records``: the Odoo records that match (one: linked; several: ambiguous, never linked),
        - ``reason``: how they match, e.g. "email jane@example.com",
        - ``already``: the record is linked already (``records`` is the linked record),
        - ``conflict``: never link it (e.g. the Odoo record is linked to another external record),
        - ``values``: JSON values given back to ``_connector_link_bind``.

        ``memo``: ``{kind: {external_id: Odoo record}}`` of the kinds matched before in the same run
        (linked or to link), e.g. the orders, to match their invoices. ``date_from``, ``date_to``:
        UTC datetimes of creation, both included, or None. ``limit``: at most this many records, the
        oldest first, or None for all. """
        raise UserError(_("%(connection)s does not link existing records.", connection=self.display_name))

    def _connector_link_bind(self, kind, external_id, record, values):
        """ Link the Odoo ``record`` to the external record ``external_id`` of ``kind``: create the
        link of the connector (a binding, or the external ID on the record), nothing else. Must be
        safe when it is linked already. """
        raise UserError(_("%(connection)s does not link existing records.", connection=self.display_name))

    def action_connector_link_records(self):
        self.ensure_one()
        return self.env['om.connector.link.wizard']._action_open(self)

    # ------------------------------------------------------------------
    # Imported customers: reference and tags
    # ------------------------------------------------------------------

    def _connector_customer_ref(self, external_id):
        """ The reference of the contact of the customer ``external_id``: the prefix of the
        connection followed by the ID, e.g. MAG-4273; False without a prefix. """
        self.ensure_one()
        prefix = (self.partner_ref_prefix or '').strip()
        return f'{prefix}{external_id}' if prefix and external_id else False

    def _connector_customer_imported(self, partner, external_id, new=False, addresses=None):
        """ Apply the customer options of the connection to the contact ``partner`` of the customer
        ``external_id``, made or updated by an import:

        - the reference (prefix + ID) when the contact has none; its addresses ``addresses`` (its
          invoice and delivery contacts) without a reference get ``<reference>-CONTACT``, then
          ``-CONTACT-2``, ``-CONTACT-3``… in the order they get one. A reference set is never replaced.
        - the customer tags of the connection, added when ``new`` (the import made the contact, or
          linked it for the first time); never removed.

        Contacts that no import touches are left as they are. """
        self.ensure_one()
        if not partner:
            return
        ref = self._connector_customer_ref(external_id)
        if ref:
            if not partner.ref:
                partner.ref = ref
            for address in (addresses or partner.browse()):
                if address == partner or address.ref or address.parent_id != partner:
                    continue
                used = set(partner.with_context(active_test=False).child_ids.mapped('ref'))
                number = 1
                while (candidate := f'{ref}-CONTACT' if number == 1 else f'{ref}-CONTACT-{number}') in used:
                    number += 1
                address.ref = candidate
        if new and self.partner_category_ids:
            partner.category_id = [Command.link(tag.id) for tag in self.partner_category_ids
                                   if tag not in partner.category_id]

    # ------------------------------------------------------------------
    # Orders: pricelist and taxes (the connection has a ``company_id``)
    # ------------------------------------------------------------------

    def _connector_pricelist(self, currency_code, label):
        """ A pricelist in the currency ``currency_code`` of an order, when it is not the currency of
        the company (found, or created as "<label> <currency>"). """
        self.ensure_one()
        if not currency_code or currency_code == self.company_id.currency_id.name:
            return self.env['product.pricelist']
        currency = self.env['res.currency'].with_context(active_test=False).search([('name', '=', currency_code)],
                                                                                   limit=1)
        if not currency:
            raise UserError(_("Unknown currency %(currency)s.", currency=currency_code))
        if not currency.active:
            currency.sudo().active = True
        Pricelist = self.env['product.pricelist'].sudo()
        return Pricelist.search([('currency_id', '=', currency.id), ('company_id', 'in', [False, self.company_id.id])],
                                limit=1) or Pricelist.create({
                                    'name': f"{label} {currency.name}",
                                    'currency_id': currency.id, 'company_id': self.company_id.id})

    def _connector_taxes(self, rates, included, account=None):
        """ The Odoo sale taxes of ``rates``, found or created.

        :param rates: ``[(percent, title)]``, e.g. ``[(10.0, 'State Tax')]``
        :param included: the prices of the order include the taxes
        :param account: the tax account of the taxes created, else the one of the company """
        self.ensure_one()
        Tax = self.env['account.tax'].sudo().with_company(self.company_id)
        taxes = Tax.browse()
        for percent, title in rates or []:
            rate = float_round(float(percent or 0.0), precision_digits=4)
            if not rate:
                continue
            candidates = Tax.search([
                ('company_id', '=', self.company_id.id), ('type_tax_use', '=', 'sale'),
                ('amount_type', '=', 'percent'), ('amount', '=', rate),
            ])
            tax = candidates.filtered(lambda t: t.price_include == included)[:1]
            if not tax:
                tax = Tax.create({
                    'name': f"{title or _('Tax')} {rate:g}%" + (_(" (included)") if included else ''),
                    'amount': rate,
                    'amount_type': 'percent',
                    'type_tax_use': 'sale',
                    'price_include_override': 'tax_included' if included else 'tax_excluded',
                    'company_id': self.company_id.id,
                    'country_id': self.company_id.account_fiscal_country_id.id,
                })
                if account:
                    (tax.invoice_repartition_line_ids | tax.refund_repartition_line_ids).filtered(
                        lambda l: l.repartition_type == 'tax').account_id = account
                self.env['om.connector.mismatch']._connector_add(self, 'tax', _(
                    "The tax %(tax)s was created for a rate of the shop: check its account and tax grids.",
                    tax=tax.name))
            taxes |= tax
        return taxes

    def _connector_activity(self, summary, note, once=True):
        """ An activity for the responsible of the connection (``responsible_id``, else its creator);
        with ``once``, not while one with this summary is open. """
        self.ensure_one()
        if once and self.activity_ids.filtered(lambda a: a.summary == summary):
            return
        responsible = self.responsible_id if 'responsible_id' in self._fields else self.env['res.users']
        self.activity_schedule('mail.mail_activity_data_todo', summary=summary, note=note,
                               user_id=(responsible or self.create_uid or self.env.user).id)

    # ------------------------------------------------------------------
    # Operations run by hand (the Run an Operation wizard)
    # ------------------------------------------------------------------

    def _connector_operations(self):
        """ The operations a user may run on this connection from the Run an Operation wizard, in
        their order: a list of dicts with

        - ``key``: the name given back to ``_connector_run_operation``,
        - ``label``, ``help``: the name and a one-line help shown to the user,
        - ``supports_range``: the operation also imports only the records of a date range,
        - ``run_now``: the operation runs at once (a test of the connection), not in jobs,
        - ``opens``: the operation opens a window of its own (a wizard of the connection), whose
          action ``_connector_run_operation`` gives,
        - ``groups``: the groups allowed to run it (xml ids, separated by commas), as its button.

        A connector lists its operations; none by default. """
        return []

    def _connector_run_operation(self, key, date_from=None, date_to=None, by='updated'):
        """ Run the operation ``key`` of ``_connector_operations`` by queuing the existing jobs of
        the connector, and give these jobs (``om.connector.job``).

        ``date_from``, ``date_to`` (UTC datetimes, both included, each may be None) restrict an
        operation that supports a range to the records created (``by='created'``) or updated
        (``by='updated'``) in the range, one job per record; such a run never moves the cursors of
        the scheduled imports. Without dates the operation does what its button does.

        An operation that runs at once (``run_now``) gives ``{'success': bool, 'message': str}``
        instead; the message may be html (Markup). An operation that ``opens`` a window gives its
        action. """
        raise UserError(_("%(store)s has no operation %(operation)s.", store=self.display_name, operation=key))

    def _connector_job_domain(self):
        return [('backend_model', '=', self._name), ('backend_id', 'in', self.ids)]

    def action_open_connector_jobs(self):
        action = self.env['ir.actions.act_window']._for_xml_id('om_connector_base.om_connector_job_action')
        action['domain'] = self._connector_job_domain()
        action['context'] = {'search_default_filter_todo_failed': 1}
        if len(self) == 1:
            action['display_name'] = _("Jobs of %(connection)s", connection=self.display_name)
        return action

    def unlink(self):
        self.env['om.connector.job'].sudo().search(self._connector_job_domain()).unlink()
        self.env['om.connector.sync'].sudo().search([('backend_model', '=', self._name),
                                                     ('backend_id', 'in', self.ids)]).unlink()
        return super().unlink()
