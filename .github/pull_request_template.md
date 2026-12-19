<!--
Thank you for contributing. Please read CONTRIBUTING.md first:
https://github.com/odoomates/odooapps/blob/20.0/CONTRIBUTING.md
-->

## What and why

<!-- What does this change, and why is it needed? -->

Fixes #<!-- issue number, if any -->

## How to test

<!-- The steps a reviewer follows to see the change, from a fresh database. -->

1.
2.

## Versions

<!-- The branch of this pull request, and the other versions that need the same change. -->

## Checklist

- [ ] The pull request targets the right version branch (`20.0`, `19.0` or `18.0`).
- [ ] **Allow edits by maintainers** is ticked (right side of the pull request), so we can rebase it before the merge.
- [ ] One commit per module, named `[TAG] module: summary` (50 characters at most).
- [ ] The tests of the module pass, and new tests cover the change.
- [ ] The module installs and upgrades on a fresh database without error or warning.
- [ ] User-facing texts are translatable.
- [ ] A data-model change has a migration script and a higher `version` in `__manifest__.py`.
- [ ] I have read and follow the [AI contribution policy](https://github.com/odoomates/odooapps/blob/20.0/AI_POLICY.md).
