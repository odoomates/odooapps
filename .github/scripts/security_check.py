#!/usr/bin/env python3
"""Security check of Odoo modules: patterns that lead to SQL injection or XSS.

    python3 security_check.py [--diff <base ref>] [file or directory ...]

With --diff, only what the lines added since <base ref> bring in is reported (git diff <base ref>), so a pull
request is checked on its own changes.

Python (read with ast):
  sql-format      cr.execute() / SQL() of a string built with %, .format(), f-string or +, directly or
                  through a variable assigned so in the same function. Values go in as parameters
                  (cr.execute(query, params), SQL("... %s", value)); identifiers through SQL.identifier().
                  As in Odoo itself, what is put in may be: literals, int() / float() / len() of a value, a
                  choice between those (a if c else b), and names assigned only those in the function (or as
                  module constants). The table of a model (x._table) goes in through SQL.identifier() from
                  17.0, where odoo.tools.SQL exists; before, it may be formatted in, and so may the sql of
                  Odoo's query builders (_query_get, _where_calc, get_sql), their values being passed apart. A query reviewed on
                  purpose carries "# pylint: disable=sql-injection".
  markup-built    Markup() of a value that is not a literal: Markup(text) escapes nothing, so text built
                  from names, labels or other input is rendered as html. Use Markup("<p>%s</p>") % value.
  markup-format   Markup(f"...") / Markup("..." % x) / Markup("...".format(x)): the values are put in before
                  Markup, so they are not escaped. Format after: Markup("...%s") % x.
  eval            eval() / exec() of anything: use ast.literal_eval or safe_eval with a fixed context.
Files (with --diff):
  junk-file       compiled python (.pyc, .pyo, __pycache__), editor and merge leftovers (.orig, .rej, .swp,
                  .DS_Store) must not be committed.
XML:
  t-raw           QWeb t-raw prints without escaping: t-out (t-esc before 15.0), or a Markup value.
  jinja-safe      "| safe" in a jinja template (14.0 and older mail templates).

Exit status 1 when anything is found.
"""
import ast
import os
import re
import sys

FORMATTING = (ast.JoinedStr,)
# the table of a model formatted in a query: accepted where there is no odoo.tools.SQL (before 17.0), otherwise
# SQL.identifier(self._table)
TABLE_FORMATTING = False
# the sql of Odoo's query builders (the where clause of _query_get, _where_calc, a query's get_sql), their values
# passed apart: before 17.0 it is joined in a query; from 17.0 it is composed with SQL()
QUERY_BUILDERS = ('_query_get', '_where_calc', 'get_sql', 'where_clause', 'select', 'subselect')
SAFE_CALLS = {'_', 'Markup', 'escape', 'html_escape', 'html_sanitize', 'plaintext2html', 'sanitize', 'join',
              'nl2br', 'html_normalize', 'Template', 'render_template', '_render_template'}


def _is_built(node):
    """ a string built at run time with %, format, f-string or + of a literal """
    if isinstance(node, ast.JoinedStr):
        return any(isinstance(v, ast.FormattedValue) for v in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
        return _is_strlike(node.left)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _is_strlike(node.left) or _is_strlike(node.right) or _is_built(node.left) or _is_built(node.right)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'format':
        return _is_strlike(node.func.value)
    return False


def _is_strlike(node):
    return (isinstance(node, ast.Constant) and isinstance(node.value, str)) or isinstance(node, ast.JoinedStr) \
        or (isinstance(node, ast.BinOp) and (_is_strlike(node.left) or _is_strlike(node.right)))


def _call_name(node):
    f = node.func
    return f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else None


def _literal_only(node):
    """ a value made only of literals (no input can reach it) """
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, ast.BinOp):
        return _literal_only(node.left) and _literal_only(node.right)
    if isinstance(node, ast.JoinedStr):
        return all(isinstance(v, ast.Constant) for v in node.values)
    return False


class Checker(ast.NodeVisitor):
    def __init__(self, path, lines):
        self.path, self.lines, self.found = path, lines, []
        self.assigns = [{}]

    def report(self, node, rule, msg, extra=()):
        """ the lines of the finding: the call, and the assignments that built its query """
        lines = set(range(node.lineno, (getattr(node, 'end_lineno', None) or node.lineno) + 1))
        for value in extra:
            lines.update(range(value.lineno, (getattr(value, 'end_lineno', None) or value.lineno) + 1))
        self.found.append((self.path, node.lineno, rule, msg, frozenset(lines)))

    def visit_FunctionDef(self, node):
        self.assigns.append({})
        self.generic_visit(node)
        self.assigns.pop()
    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Assign(self, node):
        for t in node.targets:
            if isinstance(t, ast.Name):
                self.assigns[-1].setdefault(t.id, []).append(node.value)
            elif isinstance(t, (ast.Tuple, ast.List)):
                # tables, where_clause, where_params = x._query_get(): each name comes from the call
                for element in t.elts:
                    if isinstance(element, ast.Name):
                        self.assigns[-1].setdefault(element.id, []).append(node.value)
        self.generic_visit(node)

    def visit_AugAssign(self, node):
        if isinstance(node.target, ast.Name) and isinstance(node.op, (ast.Add, ast.Mod)):
            self.assigns[-1].setdefault(node.target.id, []).append(
                ast.BinOp(left=ast.Constant(''), op=node.op, right=node.value))
        self.generic_visit(node)

    def _assigned(self, name):
        """ the values a name is assigned in the function, or as a constant of the module """
        return self.assigns[-1].get(name) or (len(self.assigns) > 1 and self.assigns[0].get(name)) or []

    def _safe(self, node, depth=0):
        """ a value no input can reach, as Odoo itself puts in queries: literals, the table of a model, numbers
        made with int() / float() / len(), and names assigned only those """
        if depth > 8:
            return False
        safe = lambda value: self._safe(value, depth + 1)  # noqa: E731
        if isinstance(node, ast.Constant):
            return True
        if isinstance(node, ast.Attribute) and node.attr == '_table':
            return TABLE_FORMATTING
        if isinstance(node, ast.Call) and _call_name(node) in ('int', 'float', 'len'):
            return True
        if isinstance(node, ast.Call) and _call_name(node) in QUERY_BUILDERS:
            return TABLE_FORMATTING
        if isinstance(node, ast.Subscript):
            return safe(node.value)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'format':
            return safe(node.func.value) and all(map(safe, node.args)) and all(safe(k.value) for k in node.keywords)
        if isinstance(node, ast.Name):
            values = self._assigned(node.id)
            return bool(values) and all(map(safe, values))
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Mod, ast.Add)):
            return safe(node.left) and safe(node.right)
        if isinstance(node, (ast.Tuple, ast.List)):
            return all(map(safe, node.elts))
        if isinstance(node, ast.IfExp):
            return safe(node.body) and safe(node.orelse)
        if isinstance(node, ast.JoinedStr):
            return all(safe(v.value) if isinstance(v, ast.FormattedValue) else True for v in node.values)
        return False

    def _reviewed(self, node):
        """ a query marked as reviewed on purpose, as in Odoo: # pylint: disable=sql-injection """
        last = getattr(node, 'end_lineno', None) or node.lineno
        return any('disable=sql-injection' in self.lines[i - 1] for i in range(node.lineno, last + 1)
                   if 0 < i <= len(self.lines))

    def _built_var(self, node):
        """ :return: the assignments that built the variable with string formatting """
        if isinstance(node, ast.Name):
            values = self.assigns[-1].get(node.id, [])
            return [v for v in values if _is_built(v) and not self._safe(v) and hasattr(v, 'lineno')] \
                or any(_is_built(v) and not self._safe(v) for v in values)
        return False

    def visit_Call(self, node):
        name = _call_name(node)
        if name in ('execute', 'SQL') and node.args:
            q = node.args[0]
            built = self._built_var(q)
            if ((_is_built(q) and not self._safe(q)) or built) and not self._reviewed(node):
                self.report(node, 'sql-format', 'query built with string formatting: pass the values as parameters, '
                                                'compose with SQL() and SQL.identifier()' if not TABLE_FORMATTING else
                            'query built with string formatting: pass the values as parameters',
                            built if isinstance(built, list) else ())
        elif name == 'Markup' and node.args:
            a = node.args[0]
            if _is_built(a) and not _literal_only(a):
                self.report(node, 'markup-format', 'values formatted before Markup() are not escaped: Markup("...%s") % value')
            elif not isinstance(a, ast.Constant) and not (isinstance(a, ast.Call) and _call_name(a) in SAFE_CALLS):
                self.report(node, 'markup-built', 'Markup() of a value that is not a literal: its content is not escaped')
        elif isinstance(node.func, ast.Name) and node.func.id in ('eval', 'exec'):
            self.report(node, 'eval', '%s() of a value: use ast.literal_eval or safe_eval' % node.func.id)
        self.generic_visit(node)


def check_py(path):
    src = open(path, encoding='utf-8', errors='replace').read()
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return []
    c = Checker(path, src.splitlines())
    c.visit(tree)
    return c.found


T_RAW = re.compile(r'\bt-raw\s*=')
JINJA_SAFE = re.compile(r'\|\s*safe\b')


def check_xml(path):
    found = []
    lines = open(path, encoding='utf-8', errors='replace').read().splitlines()
    for i, line in enumerate(lines, 1):
        if T_RAW.search(line):
            found.append((path, i, 't-raw', 't-raw prints without escaping: use t-out (t-esc before 15.0)',
                          frozenset([i])))
        if JINJA_SAFE.search(line):
            found.append((path, i, 'jinja-safe', '"| safe" prints without escaping', frozenset([i])))
    return found


SKIP_DIRS = {'.git', 'node_modules', '__pycache__', 'static', 'tests'}


def files(paths):
    for p in paths:
        if os.path.isfile(p):
            yield p
            continue
        for root, dirs, names in os.walk(p):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for n in names:
                yield os.path.join(root, n)


def added_lines(base):
    """ :return: {path: {line numbers added since base}} from git diff """
    import subprocess
    out = subprocess.run(['git', 'diff', '--unified=0', '--no-color', '--diff-filter=AM', base, '--'],
                         capture_output=True, text=True, check=True).stdout
    added, path = {}, None
    for line in out.splitlines():
        if line.startswith('+++ '):
            path = line[6:] if line.startswith('+++ b/') else None
        elif line.startswith('@@') and path:
            m = re.match(r'@@ -\S+ \+(\d+)(?:,(\d+))? @@', line)
            start, count = int(m.group(1)), int(m.group(2) or 1)
            added.setdefault(os.path.normpath(path), set()).update(range(start, start + count))
    return added


JUNK = re.compile(r'(^|/)(__pycache__/|\.DS_Store$)|\.(pyc|pyo|orig|rej|swp)$')


def junk_files(base):
    """ :return: the files added since base that must not be in the repository """
    import subprocess
    out = subprocess.run(['git', 'diff', '--name-only', '--no-renames', '--diff-filter=A', base, '--'],
                         capture_output=True, text=True, check=True).stdout
    return [(path, 0, 'junk-file', 'this file must not be committed (add it to .gitignore)', frozenset())
            for path in out.splitlines() if JUNK.search(path)]


def main(argv):
    found = []
    diff = None
    if argv[:1] == ['--diff']:
        diff = added_lines(argv[1])
        found += junk_files(argv[1])
        argv = argv[2:] or [p for p in diff if not set(p.split(os.sep)) & SKIP_DIRS]
        argv = [p for p in argv if os.path.exists(p)]
        if not argv:
            for path, line, rule, msg, _lines in found:
                print('%s:%d: [%s] %s' % (path, line, rule, msg))
            print('%d issue(s)' % len(found), file=sys.stderr)
            return 1 if found else 0
    for f in files(argv or ['.']):
        if f.endswith('.py'):
            found += check_py(f)
        elif f.endswith('.xml'):
            found += check_xml(f)
    if diff is not None:
        found = [x for x in found if x[2] == 'junk-file' or x[4] & diff.get(os.path.normpath(x[0]), set())]
    for path, line, rule, msg, _lines in sorted(found):
        print('%s:%d: [%s] %s' % (path, line, rule, msg))
    print('%d issue(s)' % len(found), file=sys.stderr)
    return 1 if found else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
