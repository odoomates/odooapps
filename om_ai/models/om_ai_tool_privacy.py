import re

from markupsafe import escape

from odoo import api, models
from odoo.exceptions import AccessError
from odoo.fields import Domain

from .om_ai_privacy_rule import MASK, mask_value

# a computed field of one kind may show the value of another field of that kind
TEXT_TYPES = ('char', 'text', 'html')
FIELD_KINDS = (TEXT_TYPES, ('integer', 'float', 'monetary'), ('date', 'datetime'))
MAX_LINK_HOPS = 3


class OmAiTool(models.Model):
    """What the tools leave out: hidden and masked fields, record filters and
    models kept away. The rules come from om.ai.privacy.rule; a module adds
    its own by extending the three methods of the first section."""
    _inherit = 'om.ai.tool'

    # ------------------------------------------------------------------
    # Where the rules come from
    # ------------------------------------------------------------------
    @api.model
    def _ai_protection_parts(self, model_name):
        """Hook: the rules of a model for this call. A rule is a dict hidden and
        masked (field names), domains (texts) and, if any, blocked."""
        rule = self.env['om.ai.privacy.rule']._rules_data().get(model_name)
        return [rule] if rule else []

    @api.model
    def _ai_protection_all(self):
        """Hook: the rules of every model for this call."""
        return list(self.env['om.ai.privacy.rule']._rules_data().values())

    @api.model
    def _ai_protection_key(self):
        """Hook: (key, data) that tell one set of rules from another: who asks,
        and the cached objects the rules are read from."""
        return (self.env.uid,), (self.env['om.ai.privacy.rule']._rules_data(),)

    @api.model
    def _ai_protection(self, model_name):
        """The rules of a model put together: the stricter wins."""
        parts = self._ai_protection_parts(model_name)
        hidden = frozenset().union(*(part['hidden'] for part in parts))
        return {
            'blocked': any(part.get('blocked') for part in parts),
            'hidden': hidden,
            'masked': frozenset().union(*(part['masked'] for part in parts)) - hidden,
            'domains': tuple(domain for part in parts for domain in part['domains']),
        }

    @api.model
    def _ai_protects_fields(self):
        """Whether some field of some model is hidden or masked for this call."""
        return any(part['hidden'] or part['masked'] or part.get('blocked') for part in self._ai_protection_all())

    # ------------------------------------------------------------------
    # Models kept away
    # ------------------------------------------------------------------
    @api.model
    def _ai_model_blocked(self, model_name):
        return self._ai_protection(model_name)['blocked']

    def _ai_model_names(self):
        """Hook: the models a ready-made tool works on, when its arguments do not
        name them. The tool is not offered when one of them is kept away."""
        self.ensure_one()
        model = self.sudo().server_action_id.model_id.model
        return (model,) if model else ()

    @api.model
    def _get_available(self, codes=None, read_only=None):
        tools = super()._get_available(codes=codes, read_only=read_only)
        if not self._ai_protects_fields():
            return tools
        return tools.filtered(lambda tool: not any(self._ai_model_blocked(name) for name in tool._ai_model_names()))

    def _ai_check_operation(self, Model, operation):
        res = super()._ai_check_operation(Model, operation)
        if self._ai_model_blocked(Model._name):
            raise AccessError(self.env._('A privacy rule keeps "%s" away from the AI.', Model._name))
        if Model._name == 'mail.tracking.value' and self.env['om.ai.privacy.rule']._rules_data():
            # the history of every tracked field, the protected ones too
            raise AccessError(self.env._('The history of the changes is not open to the AI while there are privacy '
                                         'rules.'))
        return res

    # ------------------------------------------------------------------
    # Hidden and masked fields
    # ------------------------------------------------------------------
    def _ai_field_rule(self, Model, name):
        """'hidden', 'masked' or None for a field. Copies follow the field they
        come from: see _ai_sources."""
        if not self._ai_protects_fields():
            return None
        rules = self._ai_rules_cache()
        key = (Model._name, name)
        if key not in rules:
            found = set()
            for source_model, source_name in self._ai_sources(Model, name):
                protection = self._ai_protection(source_model)
                if protection['blocked'] or source_name in protection['hidden']:
                    found.add('hidden')
                elif source_name in protection['masked']:
                    found.add('masked')
            rules[key] = 'hidden' if 'hidden' in found else 'masked' if found else None
        return rules[key]

    def _ai_rules_cache(self):
        """The rules already worked out in this transaction for this caller,
        dropped as soon as one of the rules changes."""
        key, data = self._ai_protection_key()
        key = ('om_ai_field_rules', *key)
        saved = self.env.cr.cache.get(key)
        if not saved or any(old is not new for old, new in zip(saved[0], data, strict=True)):
            saved = self.env.cr.cache[key] = (data, {})
        return saved[1]

    def _ai_sources(self, Model, name):
        """{(model, field)}: the field itself and those its value is copied or
        calculated from: the field a related field shows, the name behind the
        display name, and the fields of the same kind (texts, numbers, dates) a
        computed field depends on."""
        todo = [(Model._name, name)]
        sources = set()
        while todo:
            source = todo.pop()
            if source in sources:
                continue
            sources.add(source)
            Current = self.env[source[0]]
            field = Current._fields.get(source[1])
            if field is None:
                continue
            if field.name == 'display_name':
                paths = [Current._rec_name] if Current._rec_name else []
            elif field.related:
                paths = [field.related]
            else:
                paths = self.env.registry.field_depends.get(field, ()) if field.compute else ()
            for path in paths:
                target = self._ai_path_target(Current, path)
                if target and (field.related or field.name == 'display_name' or self._ai_same_kind(field, target)):
                    todo.append((target.model_name, target.name))
        return sources

    @staticmethod
    def _ai_same_kind(field, other):
        return any(field.type in kind and other.type in kind for kind in FIELD_KINDS)

    def _ai_path_target(self, Model, path):
        """The last field of a dotted path."""
        *hops, last = path.split('.')
        for hop in hops:
            field = Model._fields.get(hop)
            if field is None or not field.relational:
                return None
            Model = self.env[field.comodel_name]
        return Model._fields.get(last)

    def _ai_path_rule(self, Model, path):
        target = self._ai_path_target(Model, path)
        return self._ai_field_rule(self.env[target.model_name], target.name) if target else None

    # ------------------------------------------------------------------
    # Values taken from a linked record: the name of the customer in the name
    # of an order line, the phone of the contact on a lead
    # ------------------------------------------------------------------
    def _ai_links(self, Model, name):
        """{(path, what)}: the many2one paths a computed field takes its value
        from. ``what`` is 'name' when a text may hold the name of the linked
        record, 'value' when the field copies another value of it."""
        cache = self._ai_rules_cache()
        key = ('links', Model._name, name)
        if key not in cache:
            cache[key] = self._ai_find_links(Model, name)
        return cache[key]

    def _ai_find_links(self, Model, name):
        root = Model._fields[name]
        todo = [((), root)]
        done = set()
        links = set()
        while todo:
            hops, field = todo.pop()
            if (hops, field) in done:
                continue
            done.add((hops, field))
            for path in self._ai_field_paths(field):
                target, steps = self._ai_follow_path(self.env[field.model_name], path)
                if target is None or len(hops + steps) > MAX_LINK_HOPS:
                    continue
                steps = hops + steps
                named = target.type == 'many2one' or target.name in (
                    'display_name', self.env[target.model_name]._rec_name)
                if steps and named and root.type in TEXT_TYPES:
                    links.add((steps, 'name'))
                if self._ai_same_kind(root, target):
                    if steps and not named:
                        links.add((steps, 'value'))
                    todo.append((steps, target))
        return frozenset(links)

    def _ai_field_paths(self, field):
        if field.related:
            return [field.related]
        paths = list(self.env.registry.field_depends.get(field, ())) if field.compute else []
        rec_name = self.env[field.model_name]._rec_name
        return [*paths, rec_name] if field.name == 'display_name' and rec_name else paths

    def _ai_follow_path(self, Model, path):
        """The last field of a path and the many2one fields that lead to a
        record, or (None, ()) when it goes through several records."""
        steps = []
        field = None
        for name in path.split('.'):
            if field is not None:
                Model = self.env[field.comodel_name]
            field = Model._fields.get(name)
            if field is None or field.type in ('one2many', 'many2many'):
                return None, ()
            if field.type == 'many2one':
                steps.append(name)
        return field, tuple(steps)

    def _ai_link_model(self, Model, steps):
        for name in steps:
            Model = self.env[Model._fields[name].comodel_name]
        return Model

    def _ai_records_filtered(self, Model):
        rule = self.env['om.ai.privacy.rule']._rules_data().get(Model._name)
        return bool(rule and rule['domains'])

    def _ai_name_private(self, Model):
        """Whether the name of some record of the model is kept away."""
        return bool(self._ai_field_rule(Model, 'display_name')) or self._ai_records_filtered(Model)

    def _ai_name_reaches_private(self, Model):
        """The same, also for the names its own names are made of."""
        todo = [Model]
        done = set()
        while todo:
            Current = todo.pop()
            if Current._name in done:
                continue
            done.add(Current._name)
            if self._ai_name_private(Current):
                return True
            todo += [self._ai_link_model(Current, steps) for steps, what in self._ai_links(Current, 'display_name')
                     if what == 'name']
        return False

    def _ai_private_links(self, Model, name):
        """The links of a field that a rule may close."""
        cache = self._ai_rules_cache()
        key = ('private_links', Model._name, name)
        if key not in cache:
            cache[key] = [
                (steps, what) for steps, what in self._ai_links(Model, name)
                if (self._ai_name_reaches_private if what == 'name' else self._ai_records_filtered)(
                    self._ai_link_model(Model, steps))]
        return cache[key]

    def _ai_copies_private(self, Model, name):
        """Whether filtering or grouping on the field would tell something of
        a linked record that is kept away."""
        return any(
            what == 'value' or self._ai_name_private(self._ai_link_model(Model, steps))
            for steps, what in self._ai_private_links(Model, name))

    def _ai_private_names(self, record, seen=None):
        """{name: what the AI sees in its place} of a record, and of those its
        own name is made of."""
        seen = set() if seen is None else seen
        if not record or record in seen:
            return {}
        seen.add(record)
        record = record.sudo()
        names = {}
        if self._ai_field_rule(record, 'display_name') or not self._ai_in_privacy_filter(record):
            shown = self._ai_display_name(record)
            field = record._fields.get(record._rec_name)
            langs = [code for code, _name in self.env['res.lang'].get_installed()] if field and field.translate else [
                self.env.lang]
            for lang in langs:
                current = record.with_context(lang=lang)
                texts = [current.display_name, field and current[field.name]]
                names.update((text, shown) for text in texts if text and isinstance(text, str))
        for steps, what in self._ai_private_links(record, 'display_name'):
            if what == 'name':
                names.update(self._ai_private_names(self._ai_linked(record, steps), seen))
        return names

    @staticmethod
    def _ai_linked(record, steps):
        record = record.sudo()
        for name in steps:
            record = record[name]
        return record

    def _ai_without_private(self, record, field, value):
        """``value`` of a field without what it takes from linked records that
        are kept away."""
        if not value or not self._ai_protection_all():
            return value
        names = {}
        for steps, what in self._ai_private_links(record, field.name):
            linked = self._ai_linked(record, steps)
            if what == 'name':
                names.update(self._ai_private_names(linked))
            elif linked and not self._ai_in_privacy_filter(linked):
                return MASK
        if not names or not isinstance(value, str):
            return value
        if field.type == 'html':
            names.update({str(escape(name)): shown for name, shown in names.items()})
        pattern = '|'.join(re.escape(name) for name in sorted(names, key=len, reverse=True))
        return re.sub(r'(?<!\w)(?:%s)(?!\w)' % pattern, lambda match: names[match.group()], value)

    def _ai_names_protected(self, Model):
        """Whether searching the model by name would look into a protected field."""
        names = set(Model._rec_names_search or ()) | {Model._rec_name or 'display_name', 'display_name'}
        return any(self._ai_path_rule(Model, name) for name in names)

    def _ai_protect_row(self, Model, row, sources):
        """For the tools with a fixed answer: ``row`` without its hidden values,
        the masked ones masked. ``sources`` gives the field (or path) behind a key."""
        result = {}
        for key, value in row.items():
            rule = self._ai_path_rule(Model, sources[key]) if key in sources else None
            if rule == 'masked':
                value = mask_value(self._ai_path_target(Model, sources[key]), value)
            if rule != 'hidden':
                result[key] = value
        return result

    # ------------------------------------------------------------------
    # The built-in tools without the protected values
    # ------------------------------------------------------------------
    def _ai_fields_info(self, Model):
        info = super()._ai_fields_info(Model)
        if not self._ai_protects_fields():
            return info
        return {name: value for name, value in info.items() if self._ai_field_rule(Model, name) != 'hidden'}

    def _ai_query_fields_info(self, Model):
        info = super()._ai_query_fields_info(Model)
        if not self._ai_protection_all():
            return info
        info = {name: value for name, value in info.items()
                # a record is still found by its own title, see _ai_check_hop
                if not self._ai_field_rule(Model, name) and (
                    name in ('display_name', Model._rec_name) or not self._ai_copies_private(Model, name))}
        if 'display_name' in info and self._ai_names_protected(Model):
            del info['display_name']
        return info

    def _ai_display_name(self, records):
        rule = self._ai_field_rule(records, 'display_name') if records else None
        if rule == 'hidden' or (records and not self._ai_in_privacy_filter(records)):
            return '#%s' % records.id
        name = super()._ai_display_name(records)
        if rule:
            return mask_value(records._fields['display_name'], name)
        return self._ai_without_private(records, records._fields['display_name'], name)

    def _ai_format_value(self, record, field):
        value = super()._ai_format_value(record, field)
        if self._ai_field_rule(record, field.name):
            return mask_value(field, value)
        return self._ai_without_private(record, field, value)

    def _ai_values(self, Model, values, depth=0):
        if isinstance(values, dict):
            for name in values:
                if self._ai_field_rule(Model, name) == 'hidden':
                    raise ValueError(self.env._('Unknown field "%(field)s" on %(model)s.', field=name,
                                                model=Model._name))
        return super()._ai_values(Model, values, depth)

    def _ai_relation_id(self, relation, value):
        name = (value.get('id') or value.get('name')) if isinstance(value, dict) else value
        if isinstance(name, str) and name and not name.isdigit():
            self._ai_check_name_search(self.env[relation])
        record_id = super()._ai_relation_id(relation, value)
        if record_id:
            self._ai_check_records(self.env[relation].browse(record_id))
        return record_id

    def _ai_check_name_search(self, Model):
        if self._ai_names_protected(Model):
            raise ValueError(self.env._('Records of "%s" cannot be searched by name: give an id.', Model._name))

    def _ai_check_hop(self, Model, name):
        super()._ai_check_hop(Model, name)
        field = Model._fields[name]
        if not self._ai_protection_all():
            return
        if not field.relational:
            if self._ai_copies_private(Model, name):
                # the titles would show the names of linked records
                raise ValueError(self.env._('Cannot sort or group by "%s".', name))
            return
        Comodel = self.env[field.comodel_name]
        for part in (Comodel._order or '').split(','):
            if part.strip() and self._ai_field_rule(Comodel, part.split()[0]):
                raise ValueError(self.env._('Cannot sort or group by "%s".', name))

    def _ai_tool_model_fields(self, tool, model):
        result = super()._ai_tool_model_fields(tool, model)
        if self._ai_protects_fields():
            Model = self.env[model.strip()]
            for entry in result['fields']:
                if self._ai_field_rule(Model, entry['name']):
                    entry['masked'] = True
        return result

    def _ai_tool_aggregate_records(self, tool, model, filters=None, group_by=None, aggregates=None, order=None,
                                   limit=50):
        result = super()._ai_tool_aggregate_records(tool, model, filters=filters, group_by=group_by,
                                                    aggregates=aggregates, order=order, limit=limit)
        if self._ai_protection_all():
            Model = self.env[model.strip()]
            for spec in [aggregates] if isinstance(aggregates, str) else aggregates or []:
                name = str(spec).partition(':')[0]
                # the first or the last title would show the name of a linked record
                if name in Model._fields and self._ai_copies_private(Model, name):
                    raise ValueError(self.env._('Unknown field "%(field)s" on %(model)s.', field=name,
                                                model=Model._name))
        return result

    # ------------------------------------------------------------------
    # Record filters
    # ------------------------------------------------------------------
    def _ai_scope(self, Model):
        """The records of a model the tools may reach, as a domain on their ids,
        or None for all. It is read as superuser: a filter may follow a relation
        the user may not read."""
        return self._ai_filter(Model, self._ai_protection(Model._name)['domains'], self._ai_reference_domain(Model))

    def _ai_filter(self, Model, texts, extra=None):
        if not texts and extra is None:
            return None
        Rule = self.env['om.ai.privacy.rule']
        try:
            domain = Domain.AND(Rule._eval_record_domain(text) for text in texts)
            if extra is not None:
                domain &= extra
            query = Model.sudo().with_context(active_test=False)._search(domain)
        except Exception:  # a filter that cannot be read closes the model
            raise AccessError(self.env._('The record filter of "%s" is not valid: ask an administrator.',
                                         Model._name)) from None
        return Domain('id', 'in', query)

    def _ai_reference_domain(self, Model):
        """Messages, activities and other records that belong to a record a
        privacy rule keeps away stay away with it; None when there is none."""
        rules = self.env['om.ai.privacy.rule']._rules_data()
        blocked = [name for name, rule in rules.items() if rule.get('blocked')]
        filtered = {name: rule['domains'] for name, rule in rules.items() if rule['domains'] and name in self.env}
        if not blocked and not filtered:
            return None
        domains = []
        for field in Model._fields.values():
            holder = Model._fields.get(field.model_field) if field.type == 'many2one_reference' else None
            if holder is None or not field.store or not holder.store:
                continue
            if blocked:
                domains.append(Domain(holder.name, 'not in', blocked))
            for name, texts in filtered.items():
                reach = self._ai_filter(self.env[name], texts)
                ids = self.env[name].sudo().with_context(active_test=False)._search(reach)
                domains.append(Domain(holder.name, '!=', name) | Domain(field.name, 'in', ids))
        return Domain.AND(domains) if domains else None

    def _ai_in_privacy_filter(self, record):
        """Whether the privacy rules let the AI see which record this is."""
        rule = self.env['om.ai.privacy.rule']._rules_data().get(record._name)
        if not rule or not rule['domains']:
            return True
        scope = self._ai_filter(record, rule['domains'])
        return bool(record.sudo().with_context(active_test=False).search_count(
            Domain('id', '=', record.id) & scope, limit=1))

    def _ai_check_records(self, records):
        res = super()._ai_check_records(records)
        scope = self._ai_scope(records)
        if records and scope is not None:
            found = records.sudo().with_context(active_test=False).search_count(Domain('id', 'in', records.ids) & scope)
            if found != len(set(records.ids)):
                raise AccessError(self.env._('Some of these records of "%s" are not open to this connection.',
                                             records._name))
        return res

    def _ai_check_attachment(self, attachment):
        """Refuse the files of a model, a record or a field a privacy rule keeps away."""
        super()._ai_check_attachment(attachment)
        rule = self.env['om.ai.privacy.rule']._rules_data().get(attachment.res_model)
        if not rule:
            return
        record = self.env[attachment.res_model].browse(attachment.res_id) if attachment.res_model in self.env else None
        if rule.get('blocked') or attachment.res_field in rule['hidden'] | rule['masked'] or (
                record and not self._ai_in_privacy_filter(record)):
            raise AccessError(self.env._('A privacy rule keeps this file away from the AI.'))

    def _ai_domain(self, Model, filters):
        domain = super()._ai_domain(Model, filters)
        scope = self._ai_scope(Model)
        return domain if scope is None else domain & scope

    def _ai_domain_item(self, Model, item, depth, counter):
        domain = super()._ai_domain_item(Model, item, depth, counter)
        if not self._ai_protection_all() or 'any_of' in item or 'not' in item:
            return domain
        operator = str(item.get('operator') or '=').lower()
        value = item.get('value')
        if operator in ('in', 'not in') and not isinstance(value, list):
            value = [value]
        by_name = any(isinstance(entry, str) for entry in (value if isinstance(value, list) else [value]))
        path = str(item['field']).split('.')
        if not self._ai_path_scoped(Model, path):
            return domain
        return self._ai_scoped_item(Model, path, operator, value, by_name)

    def _ai_path_scoped(self, Model, path):
        """Whether a model reached by the path has a record filter or a
        protected name."""
        for name in path:
            field = Model._fields[name]
            if not field.relational:
                return False
            Model = self.env[field.comodel_name]
            if self._ai_scope(Model) is not None or self._ai_names_protected(Model):
                return True
        return False

    def _ai_scoped_item(self, Model, path, operator, value, by_name):
        """A condition that looks only into the records the tools reach, at every
        step of its path."""
        name, *rest = path
        field = Model._fields[name]
        Comodel = self.env[field.comodel_name] if field.relational else None
        if rest:
            inner = self._ai_scoped_item(Comodel, rest, operator, value, by_name)
            scope = self._ai_scope(Comodel)
            return Domain(name, 'any', inner if scope is None else inner & scope)
        domain = Domain(name, operator, value)
        if Comodel is not None and by_name:
            self._ai_check_name_search(Comodel)
            scope = self._ai_scope(Comodel)
            if scope is not None:
                domain &= Domain(name, 'any', scope)
        return domain
