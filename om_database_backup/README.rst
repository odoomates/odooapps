====================================================
Database Auto Backup & Restore - Odoo Backup Manager
====================================================

Database backups you can trust: every backup is checked after the upload, can be
encrypted and locked against deletion, is restore-tested on a schedule, is kept by
a tiered retention, and is restored from its history line. An email or a signed
webhook tells you when a backup fails, and when no good backup was made for a
number of hours. A pull agent can keep a copy on a computer the server cannot
reach.

Runs on-premise and on Odoo.sh. It cannot run on Odoo Online (no third-party
modules, no ``pg_dump`` there).

Destinations
============

* **Local or mounted folder**: the server disk, or a NAS / network drive mounted
  on the server.
* **SFTP**: password or SSH key; the server's host key is stored by the first
  connection test and checked on every connection after.
* **S3-compatible storage**: AWS S3, Backblaze B2, Wasabi, Cloudflare R2, MinIO,
  DigitalOcean Spaces, Hetzner and Scaleway Object Storage, Google Cloud Storage
  (HMAC keys). Multipart upload for large files.
* **Google Drive**: resumable upload; access limited to the files the app
  creates (``drive.file``).
* **WebDAV**: Nextcloud, ownCloud, Synology, QNAP, Apache or any WebDAV server,
  with a user and (app) password. On Nextcloud and ownCloud, large backups are
  sent in chunks. The server gives no checksum: tick **Read Back After Upload**
  to download each backup once and compare its SHA-256.
* **Dropbox**: an app folder (or a folder you choose), upload sessions, checked
  with the Dropbox content hash.
* **OneDrive** (personal or work): the app folder (``Apps/<app name>``) or all
  your files, upload sessions, checked with the hash OneDrive computes.
* **Azure Blob Storage**: an account key or a SAS token; blocks checked with MD5
  on arrival.
* **Google Cloud Storage**: a service-account JSON key; resumable upload,
  checked with the MD5 the bucket computes.

Plain FTP is not offered: it sends the password and the backup in clear text.

Delete protection
-----------------

On an S3 bucket created with **Object Lock** (AWS S3, Backblaze B2, Wasabi,
MinIO...), tick **Delete Protection** and set the days: each backup is uploaded
locked for that time, in *governance* mode (an account with a special
permission can still remove it) or *compliance* mode (nobody can, not even the
bucket owner). The connection test checks that the bucket has Object Lock. The
retention leaves a locked backup alone until its lock ends, and the history
shows **Locked Until**. Ransomware or a stolen access key cannot remove your
backups during that time.

One backup is made per run and sent to every active destination of the
configuration; each destination checks its upload and keeps its own history.

Backups
=======

* **Full**: database and filestore in the zip of the standard Odoo database
  manager, so it can also be restored there.
* **Database only**: ``pg_dump`` custom format.
* Streamed: ``pg_dump`` and the filestore are written straight into the zip (and
  the encryption), with no copy of the filestore; the temporary space is about
  one backup.
* Every upload is checked: the exit code of ``pg_dump``, the HTTP answers, the
  stored size, and the SHA-256 (local folder, Google Drive) or the checksum of
  each part (S3). A backup that is not confirmed is recorded as failed.
* **Encryption**: AES-256-GCM with a key derived from a passphrase. **Losing the
  passphrase means losing the backups.** ``lib/backup_crypto.py`` decrypts a
  backup on any computer with Python and the ``cryptography`` library::

      python3 backup_crypto.py ombk_mydb_20261213T020000Z_1a2b3c4d.zip.enc mydb.zip

Schedule and history
====================

* Per configuration: every N hours, daily, weekly or monthly, at a time of day
  in a time zone.
* A run holds a lock: never two runs of the same configuration at once.
* Each history line is written in its own transaction when the backup starts
  and when it ends: a run killed half-way shows as failed, never as nothing.
* The history shows the database, destination, size, SHA-256, check, duration
  and status; **Download**, **Restore** and **Pin** from each line.

Retention
=========

Kept per destination, counted on good, checked backups only:

=========  ==========================================================  =====================================
Tier       Window                                                      Kept
=========  ==========================================================  =====================================
Daily      the last N days (7)                                         every backup
Weekly     from the start of the previous month to the daily window    the last backup of each week
Monthly    the M months before that (12, 0 = forever)                  the last backup of each month
=========  ==========================================================  =====================================

Example, on 8 December with the defaults: 2-8 Dec every day; 1, 8, 15, 22, 29
Nov and 1 Dec; then 31 Oct, 30 Sep... back to 30 Nov of the previous year:
25 backups for a year.

* Old backups are removed only after the new backup of the same destination was
  uploaded and checked; a failed backup never takes a place.
* Only the files these backups made (by their history line and their name) are
  removed; nothing else in the folder or bucket is touched.
* The newest good backup is never removed; a pinned backup is kept forever.

Restore test
============

A backup is only good if it restores. Every week by default (or every day, or
every month; **Restore Test** tab), after a good backup, the newest backup of
each database is:

1. downloaded and checked against its SHA-256 (and decrypted);
2. restored into a scratch database named ``ombk_rt_...``, neutralized (no
   emails, no scheduled actions);
3. opened: its modules, companies, users, partners and files are counted, and
   for a full backup the newest files of the filestore must be there;
4. dropped, with its filestore.

The other destinations holding the same backup are downloaded and checked.
The result is shown on each history line and on the dashboard; a failure sends
the alert. **Test Restore Now** runs it at once (protected action). An existing
database is never touched, and a scratch database left by a stopped server is
removed by the next test.

Not on Odoo.sh: the platform does not allow creating databases. The test needs
free disk space for one more copy of the largest database, and runs in the
scheduled actions worker (see ``limit_time_real_cron`` below).

Dashboard
=========

**Backups > Dashboard**: one card per database and destination (and per pull
agent) with the last good backup, the last restore test, the size against the
previous backup, the next run and the failures of the last 30 days. Cards turn
orange (never restore-tested, size changed a lot, a recent failure) or red (last
backup failed, restore test failed, no good backup for too long). **Size trend**
shows the size of the backups over time.

Restore
=======

From a history line, into a **new** database: the file is fetched, checked
against its SHA-256, decrypted, and restored (full backups the way the standard
Odoo restore does, database-only backups with ``pg_restore``). An existing database is
never overwritten. On Odoo.sh, where the platform manages the databases, restore a
downloaded backup from the Odoo.sh project when a new database cannot be created. Options: neutralize the copy (no emails, no scheduled
actions), give it a new database id.

Alerts
======

* **Email**: only on failure (default), on every run, or never. A failure is
  always noted on the configuration.
* Email when a configuration has not made a good backup for N hours (26 by
  default): catches a scheduler that stopped without an error.
* **Webhook**: a JSON ``POST`` to the URL you give (monitoring, chat, ticket
  system), on every alert and, with *on every run*, after each good run. Events:
  ``backup_done``, ``backup_failed``, ``no_good_backup``,
  ``restore_test_failed``, ``agent_alert`` and ``test`` (button **Send Test**).
  The body holds ``event``, ``subject``, ``configuration``, ``odoo_database``,
  ``time`` (UTC) and ``details`` (one entry per database and destination). With
  a secret, the request is signed::

      X-Backup-Timestamp: 1765612800
      X-Backup-Signature: sha256=<hex HMAC-SHA256(secret, timestamp + "." + body)>

  Check the signature on the raw body and refuse old timestamps.

Pull agent
==========

A small program (``tools/om_backup_agent.py``, Python 3.10 or later, no other
library) that runs on a computer you own (office PC, NAS, a server elsewhere),
fetches the backups over HTTPS and keeps its own checked copies. The Odoo
server holds no password or key to that computer: even someone in full control
of the server cannot delete those copies.

1. **Backups > Pull Agents > New**: a name and the configurations it may fetch
   (protected action), then **New Token**. The token is shown once, with a ready
   configuration file; Odoo stores only its hash. **Revoke Token** stops the
   agent at once.
2. Save the file as ``agent.conf`` next to the program (readable only by you)
   and set ``folder``::

      [agent]
      url = https://erp.example.com
      database = mydb
      token = ombka_...
      folder = /srv/odoo-backups
      keep_daily = 7
      keep_weekly = yes
      keep_monthly = 12
      # token_file = /etc/odoo-agent/token   (instead of token)
      # ca_file = /etc/ssl/my-ca.pem         (for your own certificate authority)

3. Run it on a schedule:

   * Linux / macOS (cron): ``15 * * * * python3 /opt/om_backup_agent.py --config
     /opt/agent.conf --quiet``, or a systemd timer.
   * Windows (Task Scheduler): program ``python.exe`` (or ``py.exe``), arguments
     ``C:\odoo-agent\om_backup_agent.py --config C:\odoo-agent\agent.conf
     --quiet``, every hour.
   * Docker: from the module folder, ``docker build -t om-backup-agent -f
     tools/Dockerfile .``, then ``docker run -d -v /srv/odoo-backups:/backups -v
     /srv/agent.conf:/config/agent.conf:ro om-backup-agent`` with
     ``folder = /backups`` in the file. It pulls every hour.

The agent fetches only what its own retention keeps, writes each file to a
``.part`` file, checks its size and SHA-256, then renames it. It removes only
the backup files it fetched itself, never the newest or a pinned one, and
nothing when a run had an error. ``--verify`` checks every copy it holds again.
It reports to Odoo after each run; the agent page shows what it holds, its free
space and its errors, and an alert is sent when it reports an error or stays
silent for N hours.

Security
========

* Group **Backup Manager** (Settings > Users). Only its members see the Backups
  app.
* The **master password** of the server (database manager password) is needed,
  every time, to change the databases, destinations, encryption or retention,
  and to download or restore a backup. It is checked and never stored.
* Settings > Backups > **Require the master password**: when turned off, these
  actions ask for the user's own password instead. On by default, off by default
  on Odoo.sh (where the platform holds the master password); turning it off needs
  the master password once (on Odoo.sh the user's own password); the server
  option ``om_backup_require_master_password = True`` keeps it on.
* Other databases than the current one: always the master password, and only
  those the server's ``dbfilter`` shows; none when the database list is disabled
  (``list_db = False``) and none on Odoo.sh.
* Passwords, keys and tokens are stored encrypted with a key kept outside the
  database, so a backup does not carry the keys of the backup storage. Password
  fields are never shown back.
* The Google, Dropbox and OneDrive sign-ins use a signed, one-time state tied to
  the user who started it.
* A pull agent token is stored as a hash, shown once, and gives access only to
  the backups of the agent's configurations.
* The restore test only creates and drops databases named ``ombk_rt_...``.
* On a neutralized copy (test/staging) backups are switched off and the storage
  keys are removed: the configurations and destinations are archived, their
  passwords, keys, tokens, passphrase and webhooks are dropped, and the pull
  agent tokens are revoked. Odoo 15 has no neutralization of its own: a restore
  from the Backups app with **Neutralize** ticked does it, and a database whose
  ``database.is_neutralized`` system parameter is true counts as neutralized.

Server setup
============

* ``pg_dump``, ``pg_restore`` (and ``psql``) of the PostgreSQL version of the
  server, as for the standard database manager.
* SFTP needs the Python library ``paramiko`` (``pip install paramiko``); without
  it only the SFTP destination is unavailable.
* Backups run in the scheduled actions worker. In multi-worker mode, set
  ``limit_time_real_cron`` high enough for the largest backup (for example
  ``limit_time_real_cron = 7200``), or ``0`` for no limit. A restore runs in the
  web worker: for very large databases raise ``limit_time_real`` while
  restoring, or restore the downloaded zip with the standard database manager.
* Key for the stored secrets: the ``OM_BACKUP_KEY`` environment variable, or
  ``om_backup_key`` in the server configuration file; without them a key file is
  created once in the data directory (``om_database_backup/server.key``). A
  database restored on another server asks for its secrets again.
* Encryption passphrase: entered in the configuration (stored encrypted with
  that key), or the ``OM_BACKUP_PASSPHRASE`` environment variable /
  ``om_backup_passphrase`` option for every configuration.

Google Drive with your own Google app
-------------------------------------

In the Google Cloud console: enable the Google Drive API, create an OAuth client
of type *Web application*, add the redirect URI shown on the destination
(``https://<your Odoo>/om_database_backup/google/callback``), and enter the
client ID and secret on the destination. Then **Connect Google Drive**.

Dropbox with your own app
-------------------------

In the Dropbox App Console: create an app with *Scoped access* and *App folder*
access, add the redirect URI shown on the destination
(``https://<your Odoo>/om_database_backup/dropbox/callback``), give it the
permissions ``files.content.write``, ``files.content.read``,
``files.metadata.read`` and ``account_info.read``, and enter the app key and
secret on the destination. Then **Connect Dropbox**.

OneDrive with your own app
--------------------------

In Microsoft Entra (App registrations): register a web application with the
redirect URI shown on the destination
(``https://<your Odoo>/om_database_backup/onedrive/callback``), create a client
secret, and add the delegated Microsoft Graph permissions
``Files.ReadWrite.AppFolder`` (or ``Files.ReadWrite`` for *All my files*),
``User.Read`` and ``offline_access``. Enter the client ID, secret and tenant
(``common``, ``consumers``, ``organizations`` or your tenant id). Then **Connect
OneDrive**.

Azure Blob Storage
------------------

Create a container. Either enter the storage account key, or create a SAS
token for the container with the permissions Read, Add, Create, Write, Delete
and List, and an expiry date you will remember to renew.

Google Cloud Storage
--------------------

Create a bucket and a service account, give the service account the role
*Storage Object Admin* on that bucket, create a JSON key for it and paste the
key on the destination. (S3-compatible access with HMAC keys also works.)

Odoo Mates
==========

* Support: odoomates@gmail.com
* License: LGPL-3
