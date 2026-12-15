#!/usr/bin/env python3
"""Odoo Mates backup pull agent.

Runs on an office computer or a NAS (Windows, Linux, macOS, Docker) with Python 3.10 or later and
nothing else. It fetches the backups from Odoo over HTTPS with its own token, checks the size and
SHA-256 of each one, keeps its own copies in a folder, applies the same tiered retention as Odoo
(daily / weekly / monthly) to the copies it fetched, and reports back to Odoo.

The Odoo server holds no key to this folder and cannot delete anything in it. Encrypted backups
stay encrypted: decrypt them with backup_crypto.py and the passphrase when needed.

Files: put retention.py (from the module's lib folder) next to this file.

Usage:
    python3 om_backup_agent.py --config agent.conf            # one pull (schedule it)
    python3 om_backup_agent.py --config agent.conf --every 3600   # keep running, one pull per hour
    python3 om_backup_agent.py --config agent.conf --verify   # also re-check the SHA-256 of every copy

agent.conf (the Pull Agents screen in Odoo shows it with the token filled in):
    [agent]
    url = https://erp.example.com
    database = mydb            ; needed when the server has several databases
    token = ombka_...          ; or: token_file = /path/to/token.txt
    folder = /srv/odoo-backups
    keep_daily = 7
    keep_weekly = yes
    keep_monthly = 12          ; 0 = keep the monthly backups forever
    ca_file =                  ; optional: CA bundle for a server with its own certificate authority
"""
import argparse
import configparser
import datetime
import hashlib
import json
import logging
import os
import re
import shutil
import ssl
import sys
import time
import urllib.error
import urllib.request

VERSION = '1.0'
CHUNK = 1024 * 1024
STATE_FILE = '.om_backup_agent.json'
FILE_NAME_RE = re.compile(r'^ombk_([A-Za-z0-9_.-]+)_(\d{8}T\d{6}Z)_[0-9a-f]{8}\.(zip|dump)(\.enc)?$')

_here = os.path.dirname(os.path.abspath(__file__))
for _path in (_here, os.path.join(os.path.dirname(_here), 'lib')):
    if os.path.exists(os.path.join(_path, 'retention.py')):
        sys.path.insert(0, _path)
        break
try:
    from retention import select_kept
except ImportError:
    sys.exit("retention.py is missing: copy it from the module's lib folder next to om_backup_agent.py.")

_logger = logging.getLogger('om_backup_agent')


class AgentError(Exception):
    pass


def read_config(path):
    parser = configparser.ConfigParser(inline_comment_prefixes=(';', '#'))
    if not parser.read(path, encoding='utf-8'):
        raise AgentError("Cannot read the configuration file %s." % path)
    if not parser.has_section('agent'):
        raise AgentError("The configuration file needs an [agent] section.")
    section = parser['agent']
    token = section.get('token', '').strip()
    if not token and section.get('token_file'):
        with open(section['token_file'], encoding='utf-8') as f:
            token = f.read().strip()
    values = {
        'url': section.get('url', '').strip().rstrip('/'),
        'database': section.get('database', '').strip(),
        'token': token,
        'folder': section.get('folder', '').strip(),
        'keep_daily': section.getint('keep_daily', 7),
        'keep_weekly': section.getboolean('keep_weekly', True),
        'keep_monthly': section.getint('keep_monthly', 12),
        'ca_file': section.get('ca_file', '').strip(),
    }
    if not values['url'].startswith(('https://', 'http://')):
        raise AgentError("url must be the address of Odoo, starting with https://.")
    if values['url'].startswith('http://') and not re.match(r'^http://(localhost|127\.0\.0\.1)(:\d+)?$',
                                                            values['url']):
        _logger.warning("The Odoo address is not https: the backups and the token travel unencrypted.")
    if not values['token']:
        raise AgentError("No token: make one on the agent in Odoo (Backups > Pull Agents).")
    if not values['folder']:
        raise AgentError("folder is required.")
    if values['keep_daily'] < 1 or values['keep_monthly'] < 0:
        raise AgentError("keep_daily is at least 1 and keep_monthly at least 0.")
    return values


class Agent:

    def __init__(self, conf):
        self.conf = conf
        self.folder = os.path.abspath(conf['folder'])
        self.context = ssl.create_default_context(cafile=conf['ca_file'] or None)
        self.state_path = os.path.join(self.folder, STATE_FILE)

    # --- HTTP --------------------------------------------------------------------------------

    def _request(self, path, data=None):
        headers = {'Authorization': 'Bearer ' + self.conf['token'], 'User-Agent': 'om-backup-agent/' + VERSION}
        if self.conf['database']:
            headers['X-Odoo-Database'] = self.conf['database']
        if data is not None:
            # not application/json: Odoo 15 takes such a request for JSON-RPC and refuses it
            headers['Content-Type'] = 'text/plain; charset=utf-8'
        request = urllib.request.Request(self.conf['url'] + path, data=data, headers=headers,
                                         method='POST' if data is not None else 'GET')
        try:
            return urllib.request.urlopen(request, timeout=120, context=self.context)
        except urllib.error.HTTPError as e:
            text = e.read(500).decode('utf-8', 'replace')
            if e.code == 401:
                raise AgentError("Odoo refused the token (revoked or wrong): %s" % text) from None
            raise AgentError("Odoo answered HTTP %s on %s: %s" % (e.code, path, text)) from None
        except urllib.error.URLError as e:
            raise AgentError("Cannot reach Odoo at %s: %s" % (self.conf['url'], e.reason)) from None

    def _json(self, path, payload=None):
        data = json.dumps(payload).encode('utf-8') if payload is not None else None
        with self._request(path, data) as response:
            return json.loads(response.read().decode('utf-8'))

    # --- state -------------------------------------------------------------------------------

    def load_state(self):
        if os.path.exists(self.state_path):
            with open(self.state_path, encoding='utf-8') as f:
                return json.load(f)
        return {'files': {}}

    def save_state(self, state):
        partial = self.state_path + '.tmp'
        with open(partial, 'w', encoding='utf-8') as f:
            json.dump(state, f, indent=1, sort_keys=True)
        os.replace(partial, self.state_path)

    # --- pull --------------------------------------------------------------------------------

    def fetch(self, item):
        """Download one backup next to its final name, check size and SHA-256, then rename."""
        name = item['file_name']
        if not FILE_NAME_RE.match(name):
            raise AgentError("Refusing an unexpected file name %r." % name)
        target = os.path.join(self.folder, name)
        partial = os.path.join(self.folder, '.%s.part' % name)
        digest = hashlib.sha256()
        size = 0
        try:
            with self._request('/om_database_backup/agent/backups/%d' % item['id']) as response, \
                    open(partial, 'wb') as out:
                while chunk := response.read(CHUNK):
                    out.write(chunk)
                    digest.update(chunk)
                    size += len(chunk)
                out.flush()
                os.fsync(out.fileno())
            if size != item['size'] or digest.hexdigest() != item['sha256']:
                raise AgentError("%s arrived damaged (size or SHA-256 differs); not kept." % name)
            os.replace(partial, target)
        finally:
            if os.path.exists(partial):
                os.remove(partial)
        return target

    def run(self, verify=False):
        os.makedirs(self.folder, exist_ok=True)
        state = self.load_state()
        files = state.setdefault('files', {})
        errors, pulled, removed, damaged = [], [], [], []
        listing = self._json('/om_database_backup/agent/backups')
        items = {i['file_name']: i for i in listing.get('backups') or [] if FILE_NAME_RE.match(i['file_name'])}
        for name, item in items.items():
            if name in files:
                files[name]['pinned'] = bool(item.get('pinned'))
        # a copy removed by hand is reported, and fetched again while Odoo still has it
        for name in [n for n in files if not os.path.exists(os.path.join(self.folder, n))]:
            errors.append("%s was missing from the folder." % name)
            files.pop(name)
        # the retention decides over what is held and what Odoo offers: only backups it keeps
        # are fetched, so a backup removed here is not fetched again
        keep = self.kept(dict(files, **{n: {'database': i['database'], 'made': i['made'],
                                            'pinned': bool(i.get('pinned'))} for n, i in items.items()}))
        for item in sorted(items.values(), key=lambda b: b['made']):
            name = item['file_name']
            if name not in keep or (name in files and files[name].get('sha256') == item['sha256']):
                continue
            try:
                self.fetch(item)
            except (AgentError, OSError) as e:
                errors.append(str(e))
                _logger.error("%s", e)
                continue
            files[name] = {'sha256': item['sha256'], 'size': item['size'], 'database': item['database'],
                           'made': item['made'], 'pinned': bool(item.get('pinned')),
                           'encrypted': bool(item.get('encrypted')), 'fetched': _now()}
            pulled.append(name)
            _logger.info("Fetched %s (%s bytes)", name, item['size'])
            self.save_state(state)
        if verify:
            for name, info in files.items():
                if _file_sha256(os.path.join(self.folder, name)) != info['sha256']:
                    damaged.append(name)
        if not errors and not damaged:
            # like Odoo: old copies are removed only after every new backup arrived and was checked
            for name in [n for n in files if n not in keep]:
                os.remove(os.path.join(self.folder, name))
                files.pop(name)
                removed.append(name)
                _logger.info("Removed %s (retention)", name)
        self.save_state(state)
        newest = max(files.items(), key=lambda kv: kv[1]['made'])[0] if files else ''
        report = {'version': VERSION, 'pulled': pulled, 'removed': removed, 'errors': errors[:20],
                  'damaged': damaged, 'held': len(files), 'newest': newest,
                  'free_bytes': shutil.disk_usage(self.folder).free}
        answer = self._json('/om_database_backup/agent/report', report)
        _logger.info("Pulled %s, removed %s, holding %s; report stored: %s", len(pulled), len(removed),
                     len(files), answer.get('stored'))
        return not errors and not damaged

    def kept(self, backups):
        """Names the tiered retention keeps, per database: also every pinned backup and the
        newest one of each database."""
        today = datetime.date.today()
        by_database = {}
        for name, info in backups.items():
            by_database.setdefault(info['database'], []).append(name)
        keep = set()
        for names in by_database.values():
            moments = {n: _local(backups[n]['made']) for n in names}
            keep |= select_kept(moments.items(), today, self.conf['keep_daily'], self.conf['keep_weekly'],
                                self.conf['keep_monthly'])
            keep.add(max(names, key=lambda n: moments[n]))
            keep |= {n for n in names if backups[n].get('pinned')}
        return keep


def _now():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _local(made):
    moment = datetime.datetime.strptime(made, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc)
    return moment.astimezone().replace(tzinfo=None)


def _file_sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as f:
        while chunk := f.read(CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser(description="Fetch the Odoo backups and keep checked copies here.")
    parser.add_argument('--config', required=True, help="agent.conf")
    parser.add_argument('--every', type=int, default=0, help="keep running: one pull every N seconds")
    parser.add_argument('--verify', action='store_true', help="re-check the SHA-256 of every copy held")
    parser.add_argument('--quiet', action='store_true')
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.WARNING if args.quiet else logging.INFO,
                        format='%(asctime)s %(levelname)s %(message)s')
    try:
        agent = Agent(read_config(args.config))
    except AgentError as e:
        _logger.error("%s", e)
        return 2
    while True:
        try:
            ok = agent.run(verify=args.verify)
        except AgentError as e:
            _logger.error("%s", e)
            ok = False
        if not args.every:
            return 0 if ok else 1
        time.sleep(args.every)


if __name__ == '__main__':
    sys.exit(main())
