""" The content of a record as one short text, to tell whether it changed since its approval.

The content is what is stored: the columns of the record, its many2many links, its files,
and the same for its lines. It is read from the tables, so that it does not depend on the
language, the company or the access rights of the person looking. What only follows the
work on a record is left out: messages, followers, activities, ratings, the link to share it,
who wrote it and when.
"""
import hashlib
import json
from collections import defaultdict

from odoo.models import MAGIC_COLUMNS
from odoo.tools import SQL

BOOKKEEPING_MODELS = (
    'mail.thread', 'mail.thread.cc', 'mail.thread.main.attachment', 'mail.thread.blacklist', 'mail.thread.phone',
    'mail.activity.mixin', 'portal.mixin', 'rating.mixin',
)
BOOKKEEPING_PREFIXES = ('mail.', 'discuss.', 'bus.')
# lines a model does not declare as its own
MORE_LINES = {'stock.picking': ('move_line_ids',)}
LINE_DEPTH = 2


def content_marks(records):
    """ {id: mark} of the records; the mark changes when their content does. """
    env = records.env
    env.flush_all()
    skipped = set(MAGIC_COLUMNS) | {'parent_path'}
    for name in BOOKKEEPING_MODELS:
        if name in env:
            skipped.update(env[name]._fields)
    contents = _contents(records.browse(), records.ids, skipped, LINE_DEPTH)
    return {
        id_: hashlib.sha256(json.dumps(content, sort_keys=True, default=_plain).encode()).hexdigest()
        for id_, content in contents.items()
    }


def _plain(value):
    return bytes(value).hex() if isinstance(value, (bytes, memoryview)) else str(value)


def _contents(model, ids, skipped, depth):
    """ {id: content} of the records `ids` of a model. """
    if not ids:
        return {}
    env = model.env
    fields = [field for name, field in model._fields.items() if field.store and name not in skipped]
    columns = [field.name for field in fields if field.column_type]
    rows = env.execute_query_dict(SQL(
        "SELECT id, %s FROM %s WHERE id = ANY(%s)",
        SQL(', ').join(SQL.identifier(name) for name in columns) if columns else SQL("NULL AS none"),
        SQL.identifier(model._table), list(ids)))
    # an empty value is left out, so that a field added later changes nothing until it is filled
    contents = {row['id']: {name: value for name, value in row.items()
                            if value is not None and value is not False} for row in rows}
    _add_links(contents, model, fields)
    _add_files(contents, model, fields)
    for parent_name, link in model._inherits.items():
        parents = _contents(env[parent_name], {content[link] for content in contents.values() if link in content},
                            skipped, depth)
        for content in contents.values():
            if link in content:
                content['of ' + link] = parents.get(content[link])
    if depth:
        for name, field in model._fields.items():
            if name not in skipped and _is_lines(model, field):
                _add_lines(contents, env[field.comodel_name], field, skipped, depth)
    return contents


def _add_links(contents, model, fields):
    for field in fields:
        if field.type != 'many2many' or not field.relation or field.comodel_name.startswith(BOOKKEEPING_PREFIXES):
            continue
        for id_, linked in model.env.execute_query(SQL(
            "SELECT %(record)s, array_agg(%(linked)s ORDER BY %(linked)s) FROM %(table)s"
            " WHERE %(record)s = ANY(%(ids)s) GROUP BY %(record)s",
            record=SQL.identifier(field.column1), linked=SQL.identifier(field.column2),
            table=SQL.identifier(field.relation), ids=list(contents),
        )):
            contents[id_][field.name] = linked


def _add_files(contents, model, fields):
    names = [field.name for field in fields if field.type in ('binary', 'image') and not field.column_type]
    if not names:
        return
    for id_, name, checksum in model.env.execute_query(SQL(
        "SELECT res_id, res_field, checksum FROM ir_attachment"
        " WHERE res_model = %s AND res_id = ANY(%s) AND res_field = ANY(%s) ORDER BY id",
        model._name, list(contents), names,
    )):
        contents[id_]['file ' + name] = checksum


def _add_lines(contents, line_model, field, skipped, depth):
    by_record = defaultdict(list)
    for line_id, record_id in line_model.env.execute_query(SQL(
        "SELECT id, %(link)s FROM %(table)s WHERE %(link)s = ANY(%(ids)s) ORDER BY id",
        link=SQL.identifier(field.inverse_name), table=SQL.identifier(line_model._table), ids=list(contents),
    )):
        by_record[record_id].append(line_id)
    lines = _contents(line_model, [id_ for ids in by_record.values() for id_ in ids], skipped, depth - 1)
    for record_id, line_ids in by_record.items():
        contents[record_id][field.name] = [lines[id_] for id_ in line_ids]


def _is_lines(model, field):
    """ Whether a one2many holds the lines of the record, and not other records linked to it:
    they go with it when it is deleted, are copied with it, or are filled by the form itself. """
    if field.type != 'one2many' or not field.inverse_name or field.related:
        return False
    lines = model.env[field.comodel_name]
    link = lines._fields.get(field.inverse_name)
    if lines._abstract or not lines._auto or lines._name.startswith(BOOKKEEPING_PREFIXES):
        return False
    if link is None or link.type != 'many2one' or not link.store:
        return False
    if field.copy or (field.compute and not field.readonly) or field.name in MORE_LINES.get(model._name, ()):
        return True
    # the moves of a product are deleted with it, and are not its content
    return link.ondelete == 'cascade' and lines._name != 'stock.move'
