from collections import defaultdict

from lxml import etree
from lxml.builder import E

from odoo import api, fields, models
from odoo.exceptions import UserError

COMPARE_DEFAULT_MAX = 6
# columns side by side at most, whatever the view says: more do not fit on a screen
COMPARE_MAX = 10
X2MANY_NAMES = 5
MATRIX_ROWS = 200
NUMERIC_TYPES = ('integer', 'float', 'monetary')
BEST_TYPES = (*NUMERIC_TYPES, 'date', 'datetime')
BEST_MODES = ('min', 'max')
AGGREGATORS = ('sum', 'min', 'max', 'avg')
# not shown when the compare view is made from the form view
DEFAULT_SKIP_TYPES = (
    'binary', 'html', 'json', 'properties', 'properties_definition', 'many2one_reference', 'reference',
)
DEFAULT_SKIP_PREFIXES = ('message_', 'activity_', 'website_message', 'rating_', 'access_')
DEFAULT_SKIP_WIDGETS = ('handle',)
STATIC_TRUE = ('1', 'True', 'true')


class Base(models.AbstractModel):
    _inherit = 'base'

    # -------------------------------------------------------------------------
    # Default view
    # -------------------------------------------------------------------------

    @api.model
    def _get_default_compare_view(self):
        """ Compare view made from the form view: its readable fields, in sections named after the
        pages and groups of the form. """
        form = etree.fromstring(self.get_view(view_type='form')['arch'])
        sections = {}
        seen = set()
        for node in form.iter('field'):
            name = node.get('name')
            if name in seen or not self._compare_default_field(node):
                continue
            seen.add(name)
            # the label given by the form, e.g. "Payment Method" rather than the field name
            attrs = {'name': name, 'string': node.get('string')} if node.get('string') else {'name': name}
            sections.setdefault(self._compare_default_section(node), []).append(attrs)
        compare = E.compare(string=self._description)
        for title, names in sections.items():
            parent = compare
            if title:
                parent = E.group(string=title)
                compare.append(parent)
            for attrs in names:
                parent.append(E.field(**attrs))
        return compare

    @api.model
    def _compare_default_field(self, node):
        """ Whether the field of a form view node is shown by the default compare view. """
        name = node.get('name')
        field = self._fields.get(name)
        if not field or name in models.MAGIC_COLUMNS or name in ('display_name', self._rec_name):
            return False
        if field.type in DEFAULT_SKIP_TYPES or name.startswith(DEFAULT_SKIP_PREFIXES):
            return False
        if node.get('widget') in DEFAULT_SKIP_WIDGETS:
            return False
        # labels computed for the form
        if field.type == 'char' and field.compute and not field.store and not field.inverse:
            return False
        for element in (node, *node.iterancestors()):
            # fields hidden in some cases (mostly helpers of the form), fields of embedded sub-views
            # and of statistic buttons
            if element.get('invisible') not in (None, '', '0', 'False', 'false'):
                return False
            if element is not node and (element.tag == 'field' or element.get('name') == 'button_box'):
                return False
        return self._has_field_access(field, 'read')

    @api.model
    def _compare_default_section(self, node):
        """ Title of the section of a form field: its closest titled group, else its page. """
        for parent in node.iterancestors():
            if parent.tag in ('group', 'page') and parent.get('string'):
                return parent.get('string')
        return ''

    # -------------------------------------------------------------------------
    # View description
    # -------------------------------------------------------------------------

    @api.model
    def _compare_view_spec(self, view_id=False):
        """ What the compare view shows: fields, best values, matrices and the most records.

        :param int view_id: compare view of the model, its default view when not given
        """
        if view_id:
            view = self.env['ir.ui.view'].sudo().browse(int(view_id)).exists()
            if not view or view.model != self._name or view.type != 'compare':
                view_id = False
        arch = etree.fromstring(self.get_view(view_id or None, 'compare')['arch'])
        try:
            max_records = int(arch.get('max') or COMPARE_DEFAULT_MAX)
        except ValueError:
            max_records = COMPARE_DEFAULT_MAX
        spec = {
            'max': min(max(max_records, 2), COMPARE_MAX),
            'fields': [],
            # currency of the fields shown with the monetary widget
            'currencies': {},
            'best': {},
            'matrices': [],
        }
        for node in arch.iter('field', 'matrix'):
            if node.get('invisible') in STATIC_TRUE:
                continue
            if node.tag == 'matrix':
                spec['matrices'].append({
                    'field': node.get('field'),
                    'row': node.get('row'),
                    'value': node.get('value'),
                    'aggregator': node.get('aggregator') or 'sum',
                    'best': node.get('best'),
                    'currency': node.get('currency'),
                    'string': node.get('string'),
                })
                continue
            name = node.get('name')
            field = self._fields.get(name)
            if not field or name in spec['fields'] or not self._has_field_access(field, 'read'):
                continue
            spec['fields'].append(name)
            if node.get('widget') == 'monetary' and field.type == 'float' and 'currency_id' in self._fields:
                spec['currencies'][name] = 'currency_id'
            if node.get('best') in BEST_MODES and field.type in BEST_TYPES:
                spec['best'][name] = node.get('best')
        return spec

    @api.model
    def _compare_records(self, res_ids, max_records):
        """ Records to compare, in the given order, once each, that the user can read. """
        ids = list(dict.fromkeys(int(res_id) for res_id in res_ids or []))
        if len(ids) > max_records:
            raise UserError(self.env._("Select at most %s records to compare.", max_records))
        records = self.browse(ids).exists()
        records.check_access('read')
        return records

    # -------------------------------------------------------------------------
    # Entry point and data
    # -------------------------------------------------------------------------

    @api.model
    def action_om_compare(self, res_ids):
        """ Open the compare view on records selected in a list. """
        records = self._compare_records(res_ids, self._compare_view_spec()['max'])
        if len(records) < 2:
            raise UserError(self.env._("Select at least two records to compare."))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._("Compare %s", self._description),
            'res_model': self._name,
            'views': [(False, 'compare'), (False, 'form')],
            'domain': [('id', 'in', records.ids)],
            'context': {'om_compare_ids': records.ids},
            'target': 'current',
        }

    @api.model
    def get_compare_data(self, res_ids, view_id=False):
        """ Return what a compare view shows.

        :param list res_ids: records to compare, one column each, in this order
        :param int view_id: compare view, the default compare view of the model when not given
        :return: dict with ``max`` (records compared at most), ``records`` (web_read values, the
            one2many and many2many fields as dicts with ``count``, ``names`` and ``ids``),
            ``best`` (field name: ids of the records with the best value) and ``matrices`` (one
            dict per matrix of the view, with ``rows`` of ``cells`` in the order of the records)
        """
        spec = self._compare_view_spec(view_id)
        records = self._compare_records(res_ids, spec['max'])
        read_spec = {'display_name': {}}
        x2many = []
        for name in spec['fields']:
            field = self._fields[name]
            if field.type in ('one2many', 'many2many'):
                x2many.append(name)
                continue
            read_spec[name] = {'fields': {'display_name': {}}} if field.type == 'many2one' else {}
            currency_field = spec['currencies'].get(name)
            if field.type == 'monetary':
                currency_field = field.get_currency_field(self)
            if currency_field and self._has_field_access(self._fields[currency_field], 'read'):
                read_spec[currency_field] = {'fields': {'display_name': {}}}
        values = records.web_read(read_spec)
        for name in x2many:
            for record, record_values in zip(records, values, strict=True):
                record_values[name] = self._compare_x2many(record, name)
        return {
            'max': spec['max'],
            'records': values,
            'best': {name: self._compare_best(records, name, mode) for name, mode in spec['best'].items()},
            'matrices': [
                matrix for matrix in (self._compare_matrix(records, item) for item in spec['matrices']) if matrix
            ],
        }

    def _compare_x2many(self, record, name):
        lines = record[name]
        comodel = self.env[self._fields[name].comodel_name]
        if comodel.has_access('read'):
            lines = lines._filtered_access('read')
        else:
            lines = comodel
        return {
            'count': len(lines),
            'names': lines[:X2MANY_NAMES].mapped('display_name'),
            'ids': sorted(lines.ids),
        }

    @api.model
    def _compare_amount(self, amount, currency):
        """ Amount in the currency of the company, to compare amounts in different currencies. """
        company = self.env.company
        if not currency or currency == company.currency_id:
            return company.currency_id.round(amount)
        return currency._convert(amount, company.currency_id, company, fields.Date.context_today(self))

    @api.model
    def _compare_best_ids(self, values, mode):
        """ Keys of the best values of ``values`` (dict key: comparable value). Nothing is best when
        less than two values differ. """
        if len(set(values.values())) < 2:
            return []
        target = (min if mode == 'min' else max)(values.values())
        return [key for key, value in values.items() if value == target]

    def _compare_best(self, records, name, mode):
        """ Ids of the records with the best value of field ``name``: the lowest for ``min``, the
        highest for ``max``. Amounts are compared in the currency of the company, empty dates are
        left out. """
        field = self._fields[name]
        currency_field = field.get_currency_field(self) if field.type == 'monetary' else None
        values = {}
        for record in records:
            value = record[name]
            if field.type in ('date', 'datetime'):
                if not value:
                    continue
            elif currency_field:
                value = self._compare_amount(value, record[currency_field])
            elif field.type == 'float':
                value = round(value, 6)
            values[record.id] = value
        return self._compare_best_ids(values, mode)

    @api.model
    def _compare_label(self, field, value, short=False):
        """ Key and text of a value of ``field``, for the rows and cells of a matrix. ``short``
        names the related records by their name field, without the context of their display name
        (e.g. "White" rather than "Color: White"). """
        if field.type in ('many2one', 'one2many', 'many2many'):
            name_field = value._fields.get(value._rec_name or '')
            names = value.mapped(
                value._rec_name if short and name_field and name_field.type == 'char' else 'display_name')
            return tuple(sorted(value.ids)), ', '.join(names)
        if field.type == 'selection':
            return value, dict(field._description_selection(self.env)).get(value, '') if value else ''
        if field.type == 'boolean':
            return value, self.env._("Yes") if value else self.env._("No")
        if value is False or value is None:
            return False, ''
        return value, str(value)

    def _compare_matrix(self, records, matrix):
        """ One row per value of field ``row`` of the lines in x2many field ``field``, one cell per
        record: the ``value`` of its lines of the row, aggregated with ``aggregator`` when numeric,
        else listed. Numeric cells are in the currency of their line (its monetary currency field,
        else its ``currency_id``) and the best one of each row is marked when ``best`` is given. """
        field = self._fields.get(matrix['field'])
        if not field or field.type not in ('one2many', 'many2many') or not self._has_field_access(field, 'read'):
            return None
        Lines = self.env[field.comodel_name]
        row_field = Lines._fields.get(matrix['row'])
        value_field = Lines._fields.get(matrix['value'])
        if not (row_field and value_field and Lines.has_access('read')
                and Lines._has_field_access(row_field, 'read') and Lines._has_field_access(value_field, 'read')):
            return None
        numeric = value_field.type in NUMERIC_TYPES
        currency_field = None
        if value_field.type == 'monetary':
            currency_field = value_field.get_currency_field(Lines)
        elif numeric and matrix['currency'] in Lines._fields:
            currency_field = matrix['currency']
        aggregator = matrix['aggregator'] if matrix['aggregator'] in AGGREGATORS else 'sum'
        rows = {}
        for index, record in enumerate(records):
            for line in record[field.name]._filtered_access('read'):
                key, label = self._compare_label(row_field, line[row_field.name])
                if not label:
                    continue
                row = rows.setdefault(key, {'label': label, 'values': defaultdict(Lines.browse)})
                row['values'][index] |= line
        result_rows = []
        for key, row in sorted(rows.items(), key=lambda item: item[1]['label'].lower())[:MATRIX_ROWS]:
            cells = [None] * len(records)
            comparable = {}
            for index, lines in row['values'].items():
                if numeric:
                    amounts = lines.mapped(value_field.name)
                    value = {
                        'sum': sum(amounts),
                        'min': min(amounts),
                        'max': max(amounts),
                        'avg': sum(amounts) / len(amounts),
                    }[aggregator]
                    currency = lines[:1][currency_field] if currency_field else self.env['res.currency']
                    cells[index] = {'value': value, 'currency_id': currency.id}
                    comparable[records[index].id] = (
                        self._compare_amount(value, currency) if currency_field else round(value, 6))
                else:
                    labels = []
                    for line in lines:
                        label = self._compare_label(value_field, line[value_field.name], short=True)[1]
                        if label and label not in labels:
                            labels.append(label)
                    cells[index] = {'value': ', '.join(labels), 'currency_id': False}
            best = []
            if numeric and matrix['best'] in BEST_MODES:
                best = self._compare_best_ids(comparable, matrix['best'])
            result_rows.append({'key': str(key), 'label': row['label'], 'cells': cells, 'best': best})
        value_type = 'text'
        if numeric:
            value_type = 'monetary' if currency_field else value_field.type
        digits = value_field.get_digits(self.env) if value_field.type == 'float' else None
        return {
            'key': f"{matrix['field']}:{matrix['row']}:{matrix['value']}",
            'field': field.name,
            'string': matrix['string'] or field._description_string(self.env),
            'type': value_type,
            'digits': digits,
            'rows': result_rows,
        }
