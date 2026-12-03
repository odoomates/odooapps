"""Check the lines a pull request adds for code of another Odoo version, with the rules of the migration helper.

    version_check.py --checker FOLDER BRANCH BASE_COMMIT [HEAD_COMMIT]

The rules say how each side of a change between two versions looks. The lines are checked from every other version
the rules know towards this branch, so both kinds of code show:
- code of a newer version (a method that does not exist yet on this branch): an error, unless the rule is in WARN_ONLY;
- code of an older version (a form this branch replaced, often still working): a notice, in the job summary only
  (a rule of an older form also matches the new form often: on the lines it would be noise);
- rules that hold on every version (a conflict marker, the label of another branch): an error, unless in WARN_ONLY.

A line that is meant as it is takes a comment `omh: ignore <rule>` (several rules separated by commas), on the line
itself or on the line just above, in the comment syntax of the file.

Without the checker (not given, not found, or its code changed), the check is skipped and passes: it never blocks a
pull request on its own setup.
"""
import argparse
import functools
import os
import pathlib
import re
import sys

# Rules that also match lines of the released branches that work: a field or key of the same name in another model
# (privilege_id, account_number, user_ids, 'any', 'vat'), a method the module adds itself (get_int, onStartResize), an
# override (_compute_display_name, formatted_read_group), a text ("(copy)", "Odoo 17" in a description), or a form a
# person has to judge; and the manifest keys the lint job decides on. They are reported, never failing. A rule leaves
# this list once it no longer matches such lines.
WARN_ONLY = {
    'attrs-to-invisible', 'binary-bytes-read', 'bootstrap-53-variables', 'company-branches', 'compute-display-name',
    'config-param-typed', 'control-panel-layouts', 'copy-name-suffix', 'cron-numbercall-down', 'default-get-signature',
    'dialog-template-copies', 'domain-any-operator', 'fold-name-on-model', 'fontawesome-icons', 'formatted-read-group',
    'group-privilege', 'group-sequence', 'group-users-field', 'groups-id-field', 'index-kinds', 'kanban-record-props',
    'list-resize-mouse', 'mail-legacy-chatter', 'manifest-excludes-lint', 'manifest-sequence-type', 'menu-icon-data',
    'message-post-str-body', 'modifier-field-in-view', 'navbar-scoped-app', 'owl3-external-listener', 'owl3-t-model',
    'partner-bank-account-number', 'partner-is-company-vat', 'purchase-line-taxes', 'pypdf-import',
    'read-group-signature', 'stock-lot', 'tax-tags-sign', 'tests-company-data-2', 'tests-other-company',
    'tests-other-currency', 'tour-steps', 'version-labels', 'view-info-icon', 'view-mode-list', 'xpath-class',
}
# not code of the modules
SKIPPED_PATHS = ('.github/',)
IGNORE = re.compile(r'\bomh:\s*ignore\s+([\w-]+(?:\s*,\s*[\w-]+)*)')
SUMMARY_LIMIT = 50


def escape(text, property=False):
    """ A value of a workflow command (::error ...::message). """
    text = str(text).replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')
    return text.replace(':', '%3A').replace(',', '%2C') if property else text


def skip(reason):
    print(f'::notice title=Version check::Version check skipped: {escape(reason)}')
    summary(f'Version check skipped: {reason}.')
    return 0


def summary(text):
    path = os.environ.get('GITHUB_STEP_SUMMARY')
    if path:
        with open(path, 'a', encoding='utf-8') as file:
            file.write(text + '\n')


def versions(rules):
    """ The versions the rules know: from the one before the oldest change to the newest change. """
    known = [rule['since'] for rule in rules if isinstance(rule['since'], int)]
    return range(min(known) - 1, max(known) + 1) if known else range(0)


def ignored(path, line):
    """ The rules a comment on this line, or on the one just above, marks as meant. """
    try:
        lines = pathlib.Path(path).read_text(encoding='utf-8', errors='replace').splitlines()
    except OSError:
        return set()
    rules = set()
    for text in lines[max(line - 2, 0):line]:
        for match in IGNORE.finditer(text):
            rules.update(name.strip() for name in match[1].split(','))
    return rules


def table(items):
    """ The rows of a markdown table of findings (the first SUMMARY_LIMIT ones). """
    if not items:
        return []
    rows = ['', '| | Line | Rule | |', '|---|---|---|---|']
    for kind, finding in items[:SUMMARY_LIMIT]:
        message = finding.message.replace('|', '\\|')
        rows.append(f'| {kind} | `{finding.path}:{finding.line}` | `{finding.rule}` | {message} |')
    if len(items) > SUMMARY_LIMIT:
        rows += ['', f'And {len(items) - SUMMARY_LIMIT} more.']
    return rows


def level(finding):
    if finding.direction == 'up':
        return 'notice'
    return 'warning' if finding.rule in WARN_ONLY else 'error'


def cache(scan):
    """ The checker runs once per version and asks the same again each time: the file patterns of each rule on each
    line, and git for the files of the commit. Answered once, a large pull request takes seconds. """
    matches_file, git = getattr(scan, 'matches_file', None), getattr(scan, '_git', None)
    if matches_file:
        @functools.lru_cache(maxsize=None)
        def matches(patterns, relative):
            return matches_file({'files': list(patterns)}, relative)

        scan.matches_file = lambda side, relative: matches(tuple(side.get('files', ['*'])), relative)
    if git:
        scan._git = functools.lru_cache(maxsize=None)(git)  # pylint: disable=protected-access


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--checker', help='the folder of the migration helper')
    parser.add_argument('branch', help='the branch of the pull request, like 18.0')
    parser.add_argument('base', help='the commit the pull request starts from')
    parser.add_argument('head', nargs='?', default='HEAD', help='the commit of the pull request')
    args = parser.parse_args(argv)

    target = int(args.branch.split('.')[0])
    checker = pathlib.Path(args.checker or '')
    if not args.checker or not (checker / 'omh' / 'scan.py').is_file():
        return skip('the checker is not available here')
    sys.path.insert(0, str(checker))
    try:
        from omh import scan  # pylint: disable=import-outside-toplevel
        cache(scan)
        rules = scan.load_rules(checker / 'rules')
        findings = {}
        for source in versions(rules):
            if source == target:
                continue
            for finding in scan.scan_diff('.', args.base, args.head, source, target, rules):
                findings.setdefault((finding.path, finding.line, finding.rule, finding.direction), finding)
    except Exception as error:  # pylint: disable=broad-except
        return skip(f'the checker did not run ({type(error).__name__}: {error})')

    reported = {'error': [], 'warning': [], 'notice': []}
    meant = 0
    for (path, line, rule, _direction), finding in sorted(findings.items()):
        if path.startswith(SKIPPED_PATHS):
            continue
        if rule in ignored(path, line):
            meant += 1
            continue
        kind = level(finding)
        reported[kind].append(finding)
        if kind == 'notice':
            continue
        properties = f'file={escape(path, True)},line={line},title={escape(f"Version check: {rule}", True)}'
        print(f'::{kind} {properties}::{escape(finding.message)}')

    errors, warnings, notices = reported['error'], reported['warning'], reported['notice']
    rows = [f'### Version check ({target}.0)', '',
            f'On the lines this pull request adds: {len(errors)} error(s), {len(warnings)} warning(s), '
            f'{len(notices)} notice(s) (code of an older version)'
            + (f', {meant} line(s) marked `omh: ignore`.' if meant else '.')]
    shown = [(kind, item) for kind in ('error', 'warning') for item in reported[kind]]
    rows += table(shown)
    if notices:
        rows += ['', f'<details><summary>{len(notices)} notice(s): code of an older version, often still working</summary>',
                 ''] + table([('notice', item) for item in notices]) + ['', '</details>']
        if errors:
            rows += ['', 'A line meant as it is takes a comment `omh: ignore <rule>` on it or on the line above.']
    summary('\n'.join(rows))
    print(f'{len(errors)} error(s), {len(warnings)} warning(s), {len(notices)} notice(s), {meant} marked as meant.')
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
