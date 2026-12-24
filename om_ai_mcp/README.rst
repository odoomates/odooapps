=============================
MCP Server - Odoo for AI Apps
=============================

A Model Context Protocol (MCP) server inside Odoo; it works on Odoo Community
and Enterprise. AI apps that speak MCP (Claude.ai, Claude Desktop, Claude Code,
ChatGPT, Microsoft Copilot Studio, Cursor, VS Code, the MCP Inspector and
others) connect to Odoo with an OAuth sign-in or an MCP key of a user and use
the tools, resources and prompts of the AI engine (``om_ai``). The tools always
run as the user who owns the key, with the user's access rights and record
rules, never as superuser.

Tools
=====

The MCP server offers the tool registry of the AI engine (*AI > Configuration >
Tools*), so a tool written once serves the AI Assistant in Discuss and the MCP
clients:

* find models, list fields, search, read, count and aggregate records; filters
  combine conditions with AND, groups of alternatives (``any_of``) and
  negations (``not``), and may follow relations (``partner_id.country_id.code``);
  ``search_records`` pages through results with ``offset`` and gives the total
  and the next offset
* current user, company and allowed companies
* list and read attachments (see *Files* below)
* create, update and delete records (several per call, up to a limit), with
  ``dry_run`` to see what would change without saving
* post a note or a message in the chatter, attach a file
* ``call_model_method``: business methods of a model (``action_confirm``...)
  that an administrator listed on the model permission
* server actions given to the AI as tools by an administrator
* ``approval_status``: the state of a call that waits for a manager

Each tool comes with its JSON schema and the MCP annotations (read only,
destructive). A tool can be hidden from MCP clients with *Available to MCP
Clients* on the tool, offered only in some companies (*MCP Companies*) and
only when an app is installed (*Needs Model*).

Ready-made business tools
=========================

Off by default (archived in *AI > Configuration > Tools*): confirm quotations,
validate a delivery, post invoices, register a payment, create a lead, create a
task. Each one is offered only when its app is installed, when it is active
and when the model permission of its model allows it (*Server Actions* for the
actions, *Create* for the leads and tasks). They run as the user; when Odoo
would ask a question (a backorder...), nothing is done and the user is told to
open the document in Odoo.

Files
=====

``read_attachment`` takes an id or an ``odoo://attachment/{id}`` URI and a
``format``:

* ``auto`` (default): text files as text, pictures as image content, the text
  of PDF and Office files (Word, Excel, PowerPoint, OpenDocument) when the
  standard *Attachments List and Document Indexation* app is installed; any
  other file, or a file over the limits, as a download link.
* ``link``: only a download link. It works without signing in until it
  expires (one hour by default, at most 42 days), is signed with the database
  secret and follows the rights of the user who asked for it: a user who loses
  access to the file or to the MCP server makes the link stop working.
* ``blob``: the file itself as an embedded resource, up to the file size limit
  of the AI engine.

``list_attachments`` gives each file with its URI. Files of models that are not
open to AI apps, or of records the user may not read, are refused.

Safer reads
===========

* Fields whose name looks like a secret (password, token, API key, private
  key...) are left out of what AI apps read, filter and group on, unless the
  model permission ticks *Secret Fields*.
* Long texts are cut in lists of records (2,000 characters by default) and the
  result names the fields that were cut; ``read_record`` returns the fields it
  names in full.
* Names of linked records are shown as in the web client, also when the linked
  record belongs to a company the user does not work in; a field the user may
  not read is left out of the row and named in ``skipped_fields`` instead of
  failing the whole read. Calls see the records of all the companies of the
  user, like the web client with every company turned on.
* A filter, a sort or a group that follows a relation is checked on every model
  it goes through: the model must be open to AI apps, and secret and
  restricted fields stay hidden on the way too.
* Lines given in the values of a record (one2many and many2many fields) are
  checked on their own model: new lines need Create, lines moved from another
  record need Write and removed lines need Delete in the model permissions.
* Text of PDF and Office files is read up to a size you set (10 MB by default);
  larger files come as a download link.
* Errors sent to the AI app never contain tracebacks, SQL or database details,
  and a call that fails is rolled back completely.

Hidden fields, masked fields and record filters
===============================================

On the form of a model permission:

* **Hidden Fields**: AI apps never see them. They are left out of what is read,
  filtered, sorted, grouped and changed, also through linked records.
* **Masked Fields**: AI apps see that the field is filled, and the last 4
  characters of texts longer than 8, never the whole value.
* Related fields, and fields of the same kind (texts, numbers, dates) that Odoo
  calculates from a hidden or masked field, follow it: hiding the email hides
  the normalized email, hiding a price hides the totals made from it.
* **Records**: a filter; AI apps reach only the records that match, also
  through relations, attachments and new records.
* When fields are hidden or masked, printed reports are not offered, because
  they could show them, except those of the models with *Print Reports*.

Texts people typed, messages and the content of files are not searched for
hidden values. Business methods and server actions you allow run as usual.
These rules apply to the apps connected through MCP only.

To keep data away from every AI, the AI Assistant inside Odoo included, use
*AI > Configuration > Privacy Rules* of the AI Engine. Both apply together: the
stricter one wins. Printed reports follow the same exception for *Print
Reports*, so untick it on a model whose reports show what a privacy rule hides.

Pause
=====

While an AI administrator pauses the AI (*Settings > General Settings > AI*),
tool calls, resources and download links are refused with the message of the
administrator, and requests waiting for an approval keep waiting. Apps stay
connected and keys stay valid.

Limits per app and per user
===========================

*AI > MCP Server > Limits* gives some connections less than the model
permissions: chosen OAuth apps, the connections with an MCP key or every
connection, for chosen users, groups or everyone. A limit can make them read
only, close the models it does not list, and set for each listed model the
operations, hidden fields, masked fields and record filter. A limit never gives
more than the model permissions; when several limits match, all of them apply.
Changes work from the next call on.

Undo the changes of AI apps
===========================

*AI > AI Changes* lists the records created, changed and deleted by the record
tools, with the values before and after, the user and the app, and takes them
back: see the AI engine (``om_ai``). Business methods, such as posting an
invoice, are in the log but cannot be undone there.

Approvals and dry runs
======================

* Deletions and cancellations, and changes of more records than a number you
  set, can wait for an AI administrator (*AI > MCP Server > Approvals*). With
  *Deletions and cancellations* on, these calls wait: ``delete_records``,
  ``update_records`` that removes lines, business methods whose name says
  unlink, delete, remove, cancel or purge, the methods listed in *Methods to
  Approve* on the model permission, server actions whose code deletes or
  cancels, and the tools marked *Approve MCP Calls*. The app gets
  ``pending_approval`` with the request number; once approved, the call runs
  with the rights of the user who made it, and the app reads the result with
  ``approval_status``. A refused request changes nothing, and a request whose
  key expired or was deleted in the meantime does not run.
* ``create_records``, ``update_records`` and ``delete_records`` accept
  ``dry_run``: the app sees the values that would be created, the old and new
  values of each changed field, or the records that would be deleted, and the
  database is left as it was. During a dry run no tracking message,
  notification, invitation or mail is made, and what Odoo would do after
  saving (sending mails, calling webhooks, notifying browsers) is dropped.
  What cannot be undone: calls to other services made while the records are
  created or changed (for example a VAT number check), numbers taken from a
  sequence (the next document gets the following number), and files written
  to the file store (removed later by Odoo's clean-up).

Resources and prompts
=====================

* **Resources** (``resources/list``, ``resources/read``, resource templates):
  ``odoo://context`` (user, companies, time zone, today), ``odoo://models``
  (models open to MCP and what is allowed on each), ``odoo://model/{model}``
  (fields), ``odoo://record/{model}/{id}`` (the fields of a record, with its
  last change date), ``odoo://reports/{model}`` (printable reports),
  ``odoo://report/{report}/{ids}`` (the report as PDF) and
  ``odoo://attachment/{id}`` (a file of a record). Only models open to AI apps
  are offered, and the user's access rights, record rules
  and report groups apply.
* **Prompts** (``prompts/list``, ``prompts/get``): prompt templates of the AI
  engine with *Available to MCP* checked. Their ``{{ placeholders }}`` become
  the arguments the AI app asks for; AI apps often show them as slash
  commands. Ready-made prompts: customer summary, overdue invoices, stock to
  reorder and sales this month, each offered only when its app is installed
  (*Needs Model* on the template).

Browser AI apps (OAuth 2.1)
===========================

Apps such as Claude.ai only need the endpoint URL. When they call it without
credentials, Odoo answers 401 with a pointer to its metadata, and the app signs
in with OAuth:

* Metadata: ``/.well-known/oauth-protected-resource`` (also ``/mcp`` after it)
  and ``/.well-known/oauth-authorization-server``.
* Dynamic client registration (``/mcp/oauth/register``), on by default; an
  option makes registered apps wait for an administrator's approval, and
  registration can be turned off (administrators then add the apps in
  *AI > MCP Server > OAuth Apps*). Public apps (PKCE only) and apps with a
  client secret (Basic or in the body) are supported.
* Authorization code flow with PKCE (S256 required) on ``/mcp/oauth/authorize``:
  the user signs in to Odoo and sees a consent page with the app, where the
  answer is sent, and a **Create and modify data** switch. Off (the default),
  the app gets a read-only token: write tools are hidden and refused.
* Redirect URIs are compared exactly (only the port of 127.0.0.1 may change),
  may not hold a user name (``https://app@other.example``) and are refused with
  a clear error when malformed; ``state`` is sent back with the issuer
  (``iss``), codes are single use and live two minutes; a code used twice ends
  what it gave.
* An app that registers for reading only (``scope=mcp:read``) stays read only;
  an administrator can make any app *Read Only* on the app form, which also
  makes its existing connections read only.
* Tokens (``/mcp/oauth/token``) are bound to the user, the app and this MCP
  endpoint (resource indicators); access tokens expire after 60 minutes and
  refresh tokens rotate on each use (an old refresh token coming back ends the
  connection). Revocation on ``/mcp/oauth/revoke``. Only hashes of codes and
  tokens are stored. An address whose token requests are refused too often
  waits (HTTP 429) before it may try again.
* Users see and disconnect their apps in *AI > MCP Server > Connected Apps*;
  administrators see all of them. A cron removes expired tokens and
  connections.

Access
======

* **MCP User group**: only users in *MCP Server / MCP User* may connect.
* **MCP keys**: a user creates a key in *AI > MCP Server > Connect* (or in the
  preferences, scope *MCP*). The key only works on the MCP endpoint, not for
  the other APIs, and the usual key expiry rules apply. Keys of scope
  *MCP (read only)* only see the tools that do not change data; write tools
  are hidden and refused.
* **What AI apps may use** (*Settings > AI > MCP Server*):

  * *Only the listed models*: the models of the model permissions, nothing else.
  * *Everything the user may use*: no model names to enter. The access rights
    and record rules of the user decide, up to the level you set: read only,
    create and change, or delete too. The model permissions are then the
    exceptions: list a model to allow more or less on it or to hide fields; a
    listed model with nothing ticked, or archived, is closed.

  New databases start with everything the user may use, read only. Databases that
  had the module before keep the listed models until an administrator changes it.
  What a user may read, the AI app of this user can read and send to its provider:
  for an administrator that is nearly everything, salaries and accounting
  included.

  In both modes technical models are closed. Without being listed, the settings of
  this server, sign-ins, private keys, access profiles and backups stay closed,
  and users, roles, mail templates, the accounts of other systems and the models
  that hold rules or code can be read but not changed, without their keys and
  PIN codes. Business methods, server actions and the ready-made
  business tools always need a model permission with *Server Actions*.
* **Allowed networks**: addresses and networks (``203.0.113.7, 10.0.0.0/8``) that
  may reach the MCP server, the download links and the OAuth requests of the
  apps; empty for any. The sign-in and consent pages open in the browser of the
  user and are not limited. Apps in the cloud connect from the addresses of their
  provider. Behind a reverse proxy, Odoo needs ``proxy_mode`` to see the real
  address.
* **Model permissions** (*AI > MCP Server > Model Permissions*): the models MCP
  clients may use, each with Read, Create, Write (also chatter and
  attachments), Delete, Server Actions, the business methods AI apps may call
  and Secret Fields. With *Only the listed models*, the others are not available. Tools that
  no permission allows are not offered. *Add Models* opens many models at once
  (technical models are not offered).
* **OAuth apps and connected apps**: approve or block several apps, or
  disconnect several apps, at once from the lists.
* **Rate limit**: requests per key in a sliding window (120 per 60 seconds by
  default). Over the limit the server answers HTTP 429 with Retry-After.
* **Request size**: requests to the MCP server are limited (10 MB by default,
  a setting), OAuth requests to 256 KB; larger requests get HTTP 413 and
  requests nested too deep a parse error, both as JSON.
* **Log**: every request is logged with the user, key, client, tool, model,
  duration, status and error, in its own transaction so failures are kept.
  Refused sign-ins (unknown or expired keys and tokens, users who are not MCP
  users, refused token requests) are logged as *Denied* with the IP address,
  never with the key or token, and at most a few times a minute per address.
  Old logs and sessions are removed after the number of days you set, however
  many there are.
* **Requests and answers** can be kept in the log too (off by default): what the
  app asked and what Odoo answered, for AI administrators only. Passwords, keys,
  files and the signature of download links are left out and long texts are cut,
  but the log then holds copies of business data for as long as it is kept.
* **Answer size**: a tool or resource answer over the limit (200 KB on new
  databases, 0 for no limit; pictures and files have their own limits) is refused
  with a message that asks for fewer records or fields, and a change is not
  kept.
* **Usage** (*AI > MCP Server > Usage*): calls per user, app, tool and model,
  errors and the slowest calls, as a graph, a pivot table and a list.

Settings
========

*Settings > General Settings > AI > MCP Server*: turn the server on or off,
OAuth sign-in, app registration and approval, token and connection lifetimes,
what AI apps may use, allowed networks, rate limit and window, records per call,
answer size, text length in lists, requests and answers in the log, download link
hours, size of the PDF and Office files whose text is read, request size,
approvals, log retention, the browser origins allowed to call the
endpoint, and extra instructions sent to the AI apps.

Connect an app
==============

*AI > MCP Server > Connect* shows the endpoint (``https://<your Odoo>/mcp``,
or ``/om_mcp`` next to Odoo Enterprise's AI app) and ready-to-paste settings.
Apps with OAuth (Claude.ai and Claude Desktop custom connectors, ChatGPT,
Microsoft Copilot Studio, Claude Code with ``/mcp``) need only the URL. For
the others (apps that start local servers, through the Odoo bridge or
``mcp-remote``, Cursor, VS Code, the MCP Inspector) the key goes in an
``Authorization: Bearer <key>`` header. When the server hosts
several databases, add an ``X-Odoo-Database: <database>`` header (shown on the
page when needed). *Test the Connection* checks, inside Odoo and without
changing anything, that the server is on, that the user may connect, whether
cloud apps can reach Odoo (https), and how many tools, models and prompts the
user's apps get.

Apps that start local servers (stdio bridge)
============================================

Some MCP apps only start a program on the computer and talk to it through its
standard input and output. The module ships a small bridge for them,
``odoo_mcp_bridge.py``, downloadable from
``https://<your Odoo>/om_ai_mcp/static/bridge/odoo_mcp_bridge.py``. It needs
Python 3.8 or later and nothing else (no Node.js, no packages). It forwards
each message to the Odoo endpoint with the MCP key, keeps the MCP session,
reads JSON and server-sent event answers, starts a new session when Odoo ended
the old one and ends the session when the app stops. HTTP errors come back to
the app as JSON-RPC errors, so it never waits for an answer. The key travels
only over https (plain http is allowed for localhost). Example for
``claude_desktop_config.json``::

    {"mcpServers": {"odoo": {
        "command": "python3",
        "args": ["/path/to/odoo_mcp_bridge.py", "https://odoo.example.com/mcp"],
        "env": {"ODOO_MCP_KEY": "<your MCP key>"}}}}

Other settings: ``ODOO_MCP_DATABASE`` (when the server hosts several
databases), ``ODOO_MCP_URL`` (instead of the argument) and
``ODOO_MCP_TIMEOUT`` in seconds (300 by default). On Windows the command is
``python``. The Connect page shows the settings ready to paste.

Works next to Odoo Enterprise's AI app
======================================

The module works on Community and Enterprise. Odoo Enterprise's AI app
installs its own MCP server on ``/mcp``. Two servers cannot answer on the same
address, so when another app of the database serves ``/mcp``, this server
leaves ``/mcp`` (and its discovery address) to it and answers on its own
address, ``https://<your Odoo>/om_mcp``, with its OAuth discovery on
``/.well-known/oauth-protected-resource/om_mcp``. The server always answers on
``/om_mcp`` too, so this address keeps working whatever is installed later.
The Connect page then shows ``/om_mcp`` with a note. Odoo's AI app keeps its
OAuth sign-in on its own discovery addresses, so apps that sign in with OAuth
on ``/om_mcp`` reach this module's sign-in. Both servers keep working
side by side: Odoo's AI app is not changed. Note that the other server also
accepts full MCP keys (``MCP`` scope), where the model permissions of this
module do not apply; read-only keys and OAuth sign-ins of this module work
only here.

Protocol
========

* Streamable HTTP transport on ``/mcp`` and ``/om_mcp``: POST for JSON-RPC 2.0
  messages, the answer as JSON, or as a server-sent event when the client accepts only
  ``text/event-stream``. Notifications get 202 Accepted. GET answers 405 (no
  server-initiated stream), DELETE ends the session.
* ``initialize`` also tells the AI who is connected, the company, the other
  companies of the user and the time zone, so it does not guess them.
* Lifecycle: ``initialize`` (version negotiation), ``notifications/initialized``,
  ``ping``, ``tools/list``, ``tools/call``, ``resources/list``,
  ``resources/templates/list``, ``resources/read``, ``prompts/list``,
  ``prompts/get``, with ``nextCursor`` pagination. Protocol versions 2025-11-25,
  2025-06-18, 2025-03-26 and 2024-11-05; JSON-RPC batches for 2025-03-26.
* ``Mcp-Session-Id`` is given at initialize and checked afterwards (unknown or
  ended sessions get 404). ``MCP-Protocol-Version`` is checked (400 when not
  supported). Requests from a browser origin that is not allowed get 403.
* Tool errors (access refused, validation) come back as tool results with
  ``isError``; protocol errors as JSON-RPC errors. Tracebacks are never sent.
* Results are text (JSON), with ``structuredContent`` for 2025-06-18 and later,
  images for pictures and embedded resources for files.

Limits
======

* The server answers requests only (GET answers 405): it cannot announce
  changes, so ``listChanged`` is false for tools, resources and prompts and
  resource subscriptions are not offered. Clients list again when needed.
* OAuth: client ID metadata documents are not supported (apps register or are
  added by an administrator). The OAuth pages need a database chosen by the
  host name or a database filter, as for the Odoo login page.
* Endpoints must be served over HTTPS in production, as OAuth requires.
* Tools added by other modules that change data without using the helpers of
  the tool registry are not covered by the model permissions; hide them from
  MCP clients if needed. The access rights of the user always apply.
* Read-only keys and connections hide and refuse the tools that change data;
  they do not make the database read only for the code Odoo runs while
  reading (for example a computed field that stores a value).

Credits
=======

Odoo Mates, https://github.com/odoomates/odooapps
