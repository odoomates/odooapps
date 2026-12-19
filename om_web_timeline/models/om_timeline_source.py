import re
from datetime import UTC, datetime, time

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Domain
from odoo.tools import html2plaintext
from odoo.tools.safe_eval import safe_eval

TIMELINE_PAGE = 40
TIMELINE_MAX_PAGE = 200
SUMMARY_LENGTH = 240
ICON_PATTERN = re.compile(r'^[a-z0-9_]+$')
AMOUNT_TYPES = ('integer', 'float', 'monetary')
STATE_TYPES = ('selection', 'many2one', 'char', 'boolean')
MESSAGE_TYPES = ('email', 'comment', 'email_outgoing')
KEY_FORMAT = '%Y-%m-%d %H:%M:%S'


def _key_date(value):
    """ Sort key of a date or datetime value: a datetime string, dates at midnight. """
    if isinstance(value, datetime):
        return value.strftime(KEY_FORMAT)
    return datetime.combine(value, time.min).strftime(KEY_FORMAT)


class OmTimelineSource(models.Model):
    _name = 'om.timeline.source'
    _description = "Timeline Source"
    _order = 'sequence, id'

    name = fields.Char(required=True, translate=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    source_type = fields.Selection(
        [('records', "Records"), ('messages', "Messages"), ('activities', "Done activities")],
        string="Type", required=True, default='records',
        help="Records: documents of a model linked to the contact. Messages: emails and comments "
             "on the contact, from it or sent to it. Done activities: activities marked as done on the contact.")
    model_id = fields.Many2one(
        'ir.model', string="Model", required=True, ondelete='cascade',
        domain=[('transient', '=', False)])
    model_name = fields.Char(related='model_id.model', string="Model Name")
    partner_field = fields.Char(
        string="Contact Field",
        help="Field path from the documents to the contact, e.g. partner_id.")
    date_field = fields.Char(string="Date Field", help="Date or date and time of the event, a stored field.")
    title_field = fields.Char(string="Title Field", help="Name of the event, the name of the document when empty.")
    amount_field = fields.Char(string="Amount Field")
    currency_field = fields.Char(
        string="Currency Field", help="Currency of the amount, found from the amount field when empty.")
    state_field = fields.Char(string="Status Field", help="Shown as a badge.")
    icon = fields.Char(default='history', help="Name of a Material Symbols icon, e.g. shopping_cart.")
    domain = fields.Char(default='[]', help="Only the documents matching this domain.")
    company_id = fields.Many2one('res.company', string="Company", help="Only used in this company when set.")

    @api.onchange('source_type')
    def _onchange_source_type(self):
        if self.source_type != 'records':
            self.model_id = self.env['ir.model']._get('mail.message')

    # -------------------------------------------------------------------------
    # Constraints
    # -------------------------------------------------------------------------

    @api.constrains('source_type', 'model_id', 'partner_field', 'date_field', 'title_field', 'amount_field',
                    'currency_field', 'state_field', 'icon', 'domain')
    def _check_source(self):
        for source in self:
            source._timeline_validate()

    def _timeline_validate(self):
        self.ensure_one()
        env = self.env
        if self.icon and not ICON_PATTERN.match(self.icon):
            raise ValidationError(env._("Icon %s is not a valid icon name, e.g. shopping_cart.", self.icon))
        if self.source_type != 'records':
            if self.model_name != 'mail.message':
                raise ValidationError(env._("Message and activity sources must use the Message model."))
            return
        if self.model_name not in env:
            raise ValidationError(env._("Model %s is not installed.", self.model_name))
        model = env[self.model_name]
        if not self.partner_field or not self.date_field:
            raise ValidationError(env._("Source %s needs a contact field and a date field.", self.name))
        self._timeline_check_partner_path(model, self.partner_field)
        date = model._fields.get(self.date_field)
        if not date or date.type not in ('date', 'datetime') or not (date.store or date.inherited):
            raise ValidationError(env._(
                "Date field %(field)s must be a stored date or datetime field of %(model)s.",
                field=self.date_field, model=model._name))
        if self.title_field and self.title_field not in model._fields:
            raise ValidationError(env._(
                "Title field %(field)s does not exist on %(model)s.", field=self.title_field, model=model._name))
        if self.amount_field:
            amount = model._fields.get(self.amount_field)
            if not amount or amount.type not in AMOUNT_TYPES:
                raise ValidationError(env._(
                    "Amount field %(field)s must be a number or amount field of %(model)s.",
                    field=self.amount_field, model=model._name))
        if self.currency_field:
            currency = model._fields.get(self.currency_field)
            if not currency or currency.type != 'many2one' or currency.comodel_name != 'res.currency':
                raise ValidationError(env._(
                    "Currency field %(field)s must be a currency field of %(model)s.",
                    field=self.currency_field, model=model._name))
        if self.state_field:
            state = model._fields.get(self.state_field)
            if not state or state.type not in STATE_TYPES:
                raise ValidationError(env._(
                    "Status field %(field)s must be a selection, many2one, text or boolean field of %(model)s.",
                    field=self.state_field, model=model._name))
        try:
            Domain(self._timeline_eval_domain()).validate(model)
        except (ValueError, TypeError, NameError, SyntaxError, KeyError) as error:
            raise ValidationError(env._("Domain of source %(name)s is not valid: %(error)s",
                                        name=self.name, error=error)) from error

    @api.model
    def _timeline_check_partner_path(self, model, path):
        """ Check that ``path`` goes from ``model`` to contacts through relational fields. """
        current = model
        names = path.split('.')
        for index, name in enumerate(names):
            field = current._fields.get(name)
            if not field or not field.relational:
                raise ValidationError(self.env._(
                    "Contact field %(path)s is not a path of relational fields of %(model)s.",
                    path=path, model=model._name))
            if index == len(names) - 1 and (
                    field.type not in ('many2one', 'many2many') or field.comodel_name != 'res.partner'):
                raise ValidationError(self.env._(
                    "Contact field %s must end with a many2one or many2many field to contacts.", path))
            current = self.env[field.comodel_name]

    def _timeline_eval_domain(self):
        env = self.env
        domain = safe_eval(self.domain or '[]', {
            'uid': env.uid,
            'user': env.user,
            'company_id': env.company.id,
            'company_ids': env.companies.ids,
        })
        if not isinstance(domain, (list, tuple)):
            raise ValidationError(env._("Domain of source %s must be a list.", self.name))
        return domain

    # -------------------------------------------------------------------------
    # Sources of the current user
    # -------------------------------------------------------------------------

    @api.model
    def _timeline_sources(self, source_ids=None):
        """ Active sources the current user can read, in the allowed companies. A source whose
        model or fields the user cannot read is left out. """
        domain = Domain('company_id', 'in', [False, *self.env.companies.ids])
        if source_ids is not None:
            domain &= Domain('id', 'in', [int(source_id) for source_id in source_ids])
        return self.search(domain).filtered(lambda source: source._timeline_readable())

    def _timeline_readable(self):
        self.ensure_one()
        if not self.model_name or self.model_name not in self.env:
            return False
        model = self.env[self.model_name]
        if not model.has_access('read'):
            return False
        if self.source_type != 'records':
            return True
        current = model
        for name in self.partner_field.split('.'):
            field = current._fields.get(name)
            if not field or not current._has_field_access(field, 'read'):
                return False
            current = self.env[field.comodel_name]
        date = model._fields.get(self.date_field)
        return bool(date) and model._has_field_access(date, 'read')

    def _timeline_model(self):
        return self.env[self.model_name]

    def _timeline_field(self, name):
        """ Field ``name`` of the source model if the user can read it, else None. """
        model = self._timeline_model()
        field = model._fields.get(name or '')
        if field and model._has_field_access(field, 'read'):
            return field
        return None

    # -------------------------------------------------------------------------
    # Domains
    # -------------------------------------------------------------------------

    def _timeline_date_name(self):
        return 'date' if self.source_type != 'records' else self.date_field

    def _timeline_domain(self, partner_ids):
        """ Events of the contacts ``partner_ids``, without the filters of the user. """
        self.ensure_one()
        if self.source_type == 'messages':
            domain = (
                Domain('message_type', 'in', MESSAGE_TYPES)
                & Domain('mail_activity_type_id', '=', False)
                & (
                    (Domain('model', '=', 'res.partner') & Domain('res_id', 'in', partner_ids))
                    | Domain('author_id', 'in', partner_ids)
                    | Domain('partner_ids', 'in', partner_ids)
                )
            )
            if not self.env.user._is_internal():
                # internal notes only for employees
                domain &= Domain('is_internal', '=', False) & Domain('subtype_id.internal', '=', False)
            return domain
        if self.source_type == 'activities':
            return (
                Domain('mail_activity_type_id', '!=', False)
                & Domain('model', '=', 'res.partner') & Domain('res_id', 'in', partner_ids)
            )
        return (
            Domain(self.partner_field, 'in', partner_ids)
            & Domain(self.date_field, '!=', False)
            & Domain(self._timeline_eval_domain())
        )

    def _timeline_filter_domain(self, date_from=None, date_to=None, search=None):
        """ Domain of the filters of the user: dates (local days, both included) and text. """
        self.ensure_one()
        domain = Domain.TRUE
        name = self._timeline_date_name()
        field = self._timeline_model()._fields[name]
        if date_from:
            start = fields.Date.to_date(date_from)
            domain &= Domain(name, '>=', self._timeline_day_start(start) if field.type == 'datetime' else start)
        if date_to:
            stop = fields.Date.to_date(date_to)
            if field.type == 'datetime':
                domain &= Domain(name, '<', self._timeline_day_start(stop, next_day=True))
            else:
                domain &= Domain(name, '<=', stop)
        if search:
            if self.source_type == 'records':
                domain &= Domain('display_name', 'ilike', search)
            else:
                domain &= Domain('subject', 'ilike', search) | Domain('body', 'ilike', search)
        return domain

    @api.model
    def _timeline_day_start(self, day, next_day=False):
        """ Start of a local day of the user, as a naive UTC datetime. """
        if next_day:
            day = fields.Date.add(day, days=1)
        return datetime.combine(day, time.min, tzinfo=self.env.tz).astimezone(UTC).replace(tzinfo=None)

    def _timeline_key_domain(self, operator, key):
        """ Domain comparing the date of the events with a sort key (``<``, ``<=`` or ``=``). """
        name = self._timeline_date_name()
        field = self._timeline_model()._fields[name]
        moment = datetime.strptime(key, KEY_FORMAT)
        if field.type == 'datetime':
            return Domain(name, operator, moment)
        day = moment.date()
        midnight = moment.time() == time.min
        if operator == '<':
            return Domain(name, '<' if midnight else '<=', day)
        if operator == '<=':
            return Domain(name, '<=', day)
        return Domain(name, '=', day) if midnight else Domain.FALSE

    def _timeline_cursor_domain(self, cursor):
        """ Events after ``cursor`` (date key, source id, record id) in the order of the feed: newest
        first, then by source, then newest record first. """
        if not cursor:
            return Domain.TRUE
        key, source_id, res_id = cursor[0], int(cursor[1]), int(cursor[2])
        if self.id > source_id:
            return self._timeline_key_domain('<=', key)
        if self.id < source_id:
            return self._timeline_key_domain('<', key)
        return self._timeline_key_domain('<', key) | (
            self._timeline_key_domain('=', key) & Domain('id', '<', res_id))

    # -------------------------------------------------------------------------
    # Events
    # -------------------------------------------------------------------------

    def _timeline_fetch(self, domain, limit):
        """ Events of the source matching ``domain``, newest first, at most ``limit``. """
        self.ensure_one()
        model = self._timeline_model()
        date_name = self._timeline_date_name()
        order = f'{date_name} desc, id desc'
        if self.source_type != 'records':
            messages = model.search_fetch(
                domain, ['date', 'subject', 'body', 'record_name', 'model', 'res_id', 'author_id', 'message_type',
                         'is_internal', 'subtype_id', 'mail_activity_type_id'], order=order, limit=limit)
            return [self._timeline_message_event(message) for message in messages]
        names = ['display_name', date_name]
        optional = {}
        for key in ('title_field', 'amount_field', 'currency_field', 'state_field'):
            field = self._timeline_field(self[key])
            if field:
                optional[key] = field
                names.append(field.name)
        amount = optional.get('amount_field')
        if amount and 'currency_field' not in optional and amount.type == 'monetary':
            currency_name = amount.get_currency_field(model)
            currency = self._timeline_field(currency_name)
            if currency:
                optional['currency_field'] = currency
                names.append(currency.name)
        records = model.search_fetch(domain, names, order=order, limit=limit)
        return [self._timeline_record_event(record, optional) for record in records]

    def _timeline_event(self, record, date):
        field = record._fields[self._timeline_date_name()]
        return {
            'key': [_key_date(date), self.id, record.id],
            'source_id': self.id,
            'model': record._name,
            'res_id': record.id,
            'date': fields.Datetime.to_string(date) if field.type == 'datetime' else fields.Date.to_string(date),
            'date_type': field.type,
            'title': '',
            'summary': '',
            'author': '',
            'amount': False,
            'currency_id': False,
            'state': False,
        }

    def _timeline_record_event(self, record, optional):
        event = self._timeline_event(record, record[self.date_field])
        title = optional.get('title_field')
        value = record[title.name] if title else False
        if title and title.relational:
            value = ', '.join(value._filtered_access('read').mapped('display_name'))
        event['title'] = str(value) if value not in (False, None, '') else record.display_name
        amount = optional.get('amount_field')
        if amount:
            event['amount'] = record[amount.name]
            currency = optional.get('currency_field')
            event['currency_id'] = record[currency.name].id if currency else False
        state = optional.get('state_field')
        if state:
            event['state'] = self._timeline_state(record, state)
        return event

    @api.model
    def _timeline_state(self, record, field):
        value = record[field.name]
        if field.type == 'selection':
            if not value:
                return False
            label = dict(field._description_selection(self.env)).get(value, value)
            return {'value': value, 'label': label}
        if field.type == 'many2one':
            value = value._filtered_access('read')
            return {'value': str(value.id), 'label': value.display_name} if value else False
        if field.type == 'boolean':
            return {'value': str(value), 'label': self.env._("Yes") if value else self.env._("No")}
        return {'value': value, 'label': value} if value else False

    def _timeline_message_event(self, message):
        event = self._timeline_event(message, message.date)
        text = html2plaintext(message.body or '').strip()
        if self.source_type == 'activities':
            title = message.mail_activity_type_id.name or self.env._("Activity done")
        elif message.subject:
            title = message.subject
        elif message.model != 'res.partner' and message.record_name:
            # a message on a document: its name, e.g. the number of an order
            title = message.record_name
        elif message.is_internal or message.subtype_id.internal:
            title = self.env._("Note")
        elif message.message_type == 'email':
            title = self.env._("Email")
        else:
            title = self.env._("Message")
        event.update({
            'title': title,
            'summary': text[:SUMMARY_LENGTH] + ('...' if len(text) > SUMMARY_LENGTH else ''),
            'author': message.author_id._filtered_access('read').display_name or '',
            # the message opens the document it is posted on
            'open_model': message.model if message.model in self.env and message.res_id else False,
            'open_res_id': message.res_id if message.model in self.env else False,
        })
        return event

    # -------------------------------------------------------------------------
    # Feed of a contact
    # -------------------------------------------------------------------------

    @api.model
    def _timeline_partner_ids(self, partner_id):
        """ The contact and its child contacts, as the user can read them. """
        partner = self.env['res.partner'].browse(int(partner_id))
        partner.check_access('read')
        return self.env['res.partner'].with_context(active_test=False).search(
            [('id', 'child_of', partner.id)]).ids

    @api.model
    def _timeline_count(self, partner_ids, sources=None):
        """ Number of events of the contacts by source id, the sources the user cannot read left out. """
        counts = {}
        for source in sources if sources is not None else self._timeline_sources():
            try:
                counts[source.id] = source._timeline_model().search_count(source._timeline_domain(partner_ids))
            except AccessError:
                continue
        return counts

    @api.model
    def get_timeline_sources(self, partner_id):
        """ Sources of the history of a contact, with their number of events.

        :return: dict with ``partner`` (id and name) and ``sources`` (id, name, icon, count)
        """
        partner_ids = self._timeline_partner_ids(partner_id)
        sources = self._timeline_sources()
        counts = self._timeline_count(partner_ids, sources)
        partner = self.env['res.partner'].browse(int(partner_id))
        return {
            'partner': {'id': partner.id, 'display_name': partner.display_name},
            'sources': [
                {'id': source.id, 'name': source.name, 'icon': source.icon or 'history', 'count': counts[source.id]}
                for source in sources if source.id in counts
            ],
        }

    @api.model
    def get_timeline_events(self, partner_id, source_ids=None, date_from=None, date_to=None, search=None,
                            cursor=None, limit=TIMELINE_PAGE):
        """ One page of the history of a contact: events of all the sources merged, newest first.

        :param int partner_id: contact, its child contacts included
        :param list source_ids: only these sources, all the active ones when not given
        :param str date_from: first day (local date), included
        :param str date_to: last day (local date), included
        :param str search: text in the name of the events
        :param list cursor: key of the last event of the previous page, the first page when not given
        :param int limit: events per page
        :return: dict with ``events``, ``cursor`` (key of the last one) and ``has_more``
        """
        limit = min(max(int(limit or TIMELINE_PAGE), 1), TIMELINE_MAX_PAGE)
        partner_ids = self._timeline_partner_ids(partner_id)
        events = []
        for source in self._timeline_sources(source_ids):
            domain = (
                source._timeline_domain(partner_ids)
                & source._timeline_filter_domain(date_from, date_to, search)
                & source._timeline_cursor_domain(cursor)
            )
            try:
                # one more than a page tells whether there is a next page
                events += source._timeline_fetch(domain, limit + 1)
            except AccessError:
                continue
        events.sort(key=self._timeline_sort_key)
        if cursor:
            last = self._timeline_sort_key({'key': cursor})
            events = [event for event in events if self._timeline_sort_key(event) > last]
        page = events[:limit]
        return {
            'events': page,
            'cursor': page[-1]['key'] if page else cursor,
            'has_more': len(events) > limit,
        }

    @api.model
    def _timeline_sort_key(self, event):
        """ Order of the feed: newest date first, then source id, then newest record first. """
        key, source_id, res_id = event['key']
        return (datetime.max - datetime.strptime(key, KEY_FORMAT), int(source_id), -int(res_id))
