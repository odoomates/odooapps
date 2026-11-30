"""Check that the modules a pull request touches can go on the Odoo Apps store: a license in the manifest, an icon,
a description page and the banner the manifest names in 'images'. Any of them missing fails.

    check_store.py BASE_COMMIT
"""
import ast
import pathlib
import subprocess
import sys

# the licenses the Odoo Apps store accepts
LICENSES = {
    'GPL-2', 'GPL-2 or any later version', 'GPL-3', 'GPL-3 or any later version', 'AGPL-3', 'LGPL-3',
    'Other OSI approved licence', 'OEEL-1', 'OPL-1', 'Other proprietary',
}


def touched_modules(base):
    paths = subprocess.run(['git', 'diff', '--name-only', base, 'HEAD'], capture_output=True, text=True,
                           check=True).stdout.split()
    tops = {pathlib.PurePath(path).parts[0] for path in paths if '/' in path}
    return sorted(top for top in tops if pathlib.Path(top, '__manifest__.py').is_file())


def read_manifest(module):
    source = pathlib.Path(module, '__manifest__.py').read_text(encoding='utf-8', errors='replace')
    try:
        return ast.literal_eval(source[source.index('{'):])
    except (ValueError, SyntaxError):
        return None


def problems(module):
    manifest = read_manifest(module)
    if manifest is None:
        yield '__manifest__.py', 'The manifest cannot be read as a Python dictionary.'
        return
    if not manifest.get('installable', True):
        return
    license_ = manifest.get('license')
    if not license_:
        yield '__manifest__.py', "No license: add 'license': 'LGPL-3' (or the license of the module)."
    elif license_ not in LICENSES:
        yield '__manifest__.py', f"The Odoo Apps store does not know the license {license_!r}."
    description = pathlib.Path(module, 'static', 'description')
    if not (description / 'icon.png').is_file():
        yield 'static/description/icon.png', 'No icon: add static/description/icon.png.'
    if not (description / 'index.html').is_file():
        yield 'static/description/index.html', 'No description page: add static/description/index.html.'
    images = manifest.get('images') or []
    if not images:
        yield '__manifest__.py', "No banner: add static/description/banner.gif (or .png) and name it in 'images'."
    for image in images:
        if not pathlib.Path(module, image).is_file():
            yield '__manifest__.py', f"The banner {image} named in 'images' is missing."


def main():
    errors = 0
    for module in touched_modules(sys.argv[1]):
        for path, message in problems(module):
            print(f'::error file={module}/{path}::{module}: {message}')
            errors += 1
    if errors:
        print(f'{errors} problem(s): the Odoo Apps store refuses these modules until they are fixed.')
        return 1
    print('The modules of this pull request are ready for the Odoo Apps store.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
