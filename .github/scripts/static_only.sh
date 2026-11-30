#!/usr/bin/env bash
# skip=true when every file a pull request (or a push) changes is a store page file, an image or a text document
# (.rst, .md): the tests and the lint have nothing to check then, so their jobs end at once, green. The .rst files
# are still read the way Odoo reads them, and an error in them fails the job. Anything else, or any doubt: skip=false.
set -uo pipefail

files=""
if [ "${GITHUB_EVENT_NAME:-}" = "pull_request" ] && [ -n "${PR:-}" ]; then
    files=$(gh api "repos/$GITHUB_REPOSITORY/pulls/$PR/files" --paginate --jq '.[].filename') || files=""
elif [ "${GITHUB_EVENT_NAME:-}" = "push" ] && [ -n "${BEFORE:-}" ] && [ "${BEFORE//0/}" != "" ]; then
    # the compare lists 300 files at most: with that many, run everything
    files=$(gh api "repos/$GITHUB_REPOSITORY/compare/$BEFORE...$GITHUB_SHA" --jq 'if (.files | length) >= 300 then "-" else .files[].filename end') || files=""
fi

skip=false
if [ -n "$files" ] && ! grep -vqE '(^|/)static/description/|\.(png|jpe?g|gif|svg|webp|ico|rst|md)$' <<<"$files"; then
    skip=true
fi

# the README.rst of a module is rendered by Odoo (docutils): a syntax error there would only show in a log
if [ "$skip" = true ] && grep -qE '\.rst$' <<<"$files"; then
    root="$(cd "$(dirname "$0")/../.." && pwd)"
    pip install --quiet docutils >/dev/null 2>&1 || { echo "skip=false"; echo "skip=false" >> "$GITHUB_OUTPUT"; exit 0; }
    failed=0
    while read -r rst; do
        [ -f "$root/$rst" ] || continue
        if ! python3 -c 'import sys
from docutils.core import publish_doctree
from docutils.utils import SystemMessage
try:
    publish_doctree(open(sys.argv[1], encoding="utf-8").read(), source_path=sys.argv[2],
                    settings_overrides={"halt_level": 3, "report_level": 5})
except SystemMessage as error:
    sys.exit(str(error).splitlines()[0])' "$root/$rst" "$rst"; then
            echo "::error file=$rst::reStructuredText error"
            failed=1
        fi
    done < <(grep -E '\.rst$' <<<"$files")
    [ "$failed" = 0 ] || exit 1
fi
printf '%s\n' "$files" | sed 's/^/  /'
echo "skip=$skip"
echo "skip=$skip" >> "$GITHUB_OUTPUT"
