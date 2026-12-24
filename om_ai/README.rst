=================================
AI Engine - Your Own AI Providers
=================================

One AI engine for Odoo 20, on Community and Enterprise. You connect your own AI provider with
your own key, or a model server on your own machine. Nothing goes through
Odoo Mates and no key of ours is used. Other modules build their AI features
on this engine.

Providers
=========

* **OpenAI compatible APIs** (one adapter): OpenAI, Mistral, Groq, DeepSeek,
  xAI, OpenRouter, Together, Perplexity, or any other compatible endpoint.
* **Native adapters**: Anthropic Messages API, Google Gemini API, Azure OpenAI
  (the v1 API with a base URL ending in ``/openai/v1``, or the deployment
  routes with an API version).
* **Local model servers** (OpenAI compatible, no key): Ollama, LM Studio,
  vLLM, LocalAI, with their usual local addresses filled in.

Each provider has a base URL, an API key, extra headers, a timeout and a
number of retries. **Test Connection** asks the provider for its model list,
and **Fetch Models** adds the models it returns.

The API key is kept on the server. It is never sent to the browser: the
stored key cannot be read through any RPC call, administrators included. The
form only has a field to type in a new key.

Models and defaults
===================

* Models have capabilities (chat, vision, tools, JSON output, embeddings), a
  context size and prices per million tokens (editable) for cost estimates.
* For each company you set a default model per purpose: Chat, Fast, Vision,
  Embeddings. Features ask for a purpose, not a model. Fast and Vision fall
  back to the Chat model.
* **Backup model**: answers when the chosen model cannot, that is no answer in
  time, no connection, a busy (408, 425, 429) or failing (5xx) provider after
  the normal retries, a refused key or an account without credit (401, 402,
  403), a model that is gone (404). It is not used for a request the provider
  refuses as wrong (400, 422), nor for our own limits, access rights or pause,
  nor for embeddings.

  * It is only asked when it can do the job: pictures need Vision, tools need
    Tools, a JSON answer needs JSON Output.
  * An answer whose text already started to appear is not started again. An
    agent that switched keeps the backup model until it is done.
  * What was meant for a **local model** goes to a provider outside only when
    *Local models may use an outside backup* is ticked (off by default). A
    backup counts as local when its server type is local or *Custom* and its
    address is private; one at a public address counts as outside.
  * The usage log keeps both calls: the one that failed, and the one of the
    backup model, marked as such. When both fail the message names both.

Pause AI
========

*Settings > General Settings > AI > Pause AI* (AI administrators, per company)
stops everything at once: nothing is sent to any provider, no tool runs and no
proposed change is confirmed. Users see your message, or a standard one.

* A new question to the AI Assistant gets the message; questions already in
  the queue wait and are answered after the pause, like the AI fields to fill.
* Customers on live chat and WhatsApp are passed to a person.
* Connected AI apps keep their sign-in and keys, but each call is refused with
  the message.
* **Test Connection**, **Fetch Models** and the test of a tool by an AI
  administrator still work.

Privacy rules
=============

*AI > Configuration > Privacy Rules* keeps data away from every AI, on top of
the access rights of the user who asks. A rule only takes away. There is no
rule by default. For each model, choose:

* **Keep the whole model away**: the AI cannot list, read, count or change its
  records, and links to them show only their number.
* **Hidden Fields**: left out of what is read, filtered, sorted, grouped and
  changed, also through linked records.
* **Masked Fields**: the AI sees that the field is filled and the last 4
  characters of texts longer than 8.
* **Records the AI May Reach**: a filter. The other records are out of reach,
  also through links, and are shown there by their number.

Related fields, and fields of the same kind (texts, numbers, dates) that Odoo
calculates from a protected field, follow it. Messages, activities and files of
a record kept away stay away with it. A text or a value that Odoo takes from a
linked record kept away, such as the customer in the name of an order line or
the phone on a lead, shows the number of the record or a mask in its place, and
the AI cannot filter, sort or group on it; a record is still found by its title.
The history of changes is closed to the AI while there is a rule. The rules hold
for the AI Assistant, the AI fields, live chat, WhatsApp and the MCP server,
where they add up with the model permissions and limits.

Not covered:

* what people write, paste or upload to the AI themselves, the text selected in
  the editor, and what someone typed in another field or in a message
* the content of files that belong to records the AI may reach
* models made from others, such as analysis reports, the lines of a document or
  the variants of a product: add a rule for each
* what the code of a server action, a business method or a tool of another
  module reads and answers. The rule still decides which model and records they
  are given
* the name of the user and of the company, which the assistant always knows

Python API
==========

.. code-block:: python

    result = self.env['om.ai']._ai_chat(
        [{'role': 'system', 'content': 'You write short replies.'},
         {'role': 'user', 'content': 'Thank the customer for the order.'}],
        purpose='fast', feature='my_feature')
    result['text']   # also: tool_calls, json, usage, model, provider, backup

* ``_ai_chat(messages, purpose='chat', model=None, tools=None, json_schema=None,
  images=None, stream=False, feature=None, max_tokens=None, temperature=None,
  on_delta=None)``: the same message, tool call and usage format for every
  provider. ``json_schema`` returns the parsed answer in ``result['json']``.
  ``images`` adds pictures to the last user message. With ``stream=True``,
  ``on_delta(text)`` gets each piece as it arrives.
* ``_ai_embed(texts)``: one vector per text.
* ``_ai_run_agent(messages, tools=None, user=None, max_steps=6)``: lets the AI
  call tools until it answers. Tools run as the user, never as superuser,
  so access rights, record rules and field groups apply. Tools that are not
  read-only are not run: they come back in ``pending_actions``, and
  ``_ai_confirm_action`` runs one once the user confirms it.
* Busy (429) and failing (5xx) providers are retried with a growing pause.
  Errors are raised as a ``UserError`` with the provider's message.
* ``result['model']`` is the model that answered and ``result['backup']`` tells
  whether it is the backup model. A module with a loop of its own calls
  ``engine = engine._ai_follow(result)`` to stay on it.
* ``_ai_pause_message(company=None)`` returns the text to show while the AI is
  paused, else ``False``. A module with a queue leaves the jobs of
  ``_ai_paused_companies()`` waiting and extends ``_om_ai_on_resume`` of
  ``res.company`` to start them again.

Tools
=====

A registry of functions the AI may call (*AI > Configuration > Tools*). Each
tool has a code, a description, a JSON schema for its parameters, a read-only
flag, and optionally the models and groups it is limited to. All tools run
as the user who asks, never as superuser. Read-only tools:

* find models, list the fields of a model
* search records, page by page (``offset``, with the total and the next
  offset), read a record; filters combine conditions with AND, groups of
  alternatives (``any_of``) and negations (``not``), and may follow relations
  (``partner_id.country_id.code``): every field and model on the way is checked
* names of linked records are shown as in the web client, and a field the user
  may not read is left out of the row (``skipped_fields``) instead of failing
  the whole read
* count records, grouped by a field if needed
* aggregate records: sum, average, min, max or count, grouped by up to three
  fields (dates by day, week, month, quarter or year)
* the current user: company, allowed companies, time zone, language, today
* list the attachments of a record, read an attachment (text files as text,
  images as pictures, within a size limit)

Tools that change data (not read-only, so the AI Assistant asks the user to
confirm them):

* create records (one or several, lines included), update records, delete
  records, at most a set number of records per call
* post a note or a message in the chatter of a record
* upload an attachment to a record (base64, within a size limit)

**Server actions as tools**: create a tool, pick a server action, and give it
a name, a description and a parameters schema. The action runs as the user
with the arguments in the context key ``ai_arguments`` and the records given
in ``record_ids`` as active records.

The number of records per call and the file size limit are set in
*Settings > General Settings > AI > Tool Limits*.

To add a tool, a module adds an ``om.ai.tool`` record and a method
``_ai_tool_<name>(self, tool, **arguments)`` on ``om.ai.tool``. A module can
limit what the tools may do on a model by overriding
``_ai_check_operation(Model, operation)`` (operations read, create, write,
unlink, post and method; it is also asked for the models a filter goes through
and for the lines given in one2many values), and change how long texts are cut in lists of
records with ``_ai_text_limit()`` and ``_ai_note_truncated()`` (the MCP server
uses them to send longer texts and to name the fields that were cut).

A module adds its own rules to the privacy rules with ``_ai_protection_parts``,
``_ai_protection_all`` and ``_ai_protection_key``. A tool that does not use the
helpers of the registry names its models in ``_ai_model_names`` and applies the
rules with ``_ai_scope(Model)``, ``_ai_check_records(records)`` and
``_ai_protect_row(Model, row, sources)``.

Usage log and limits
====================

* Every call is logged: user, company, feature, provider, model, prompt and
  completion tokens, estimated cost, duration, status and error. Users see
  only their own usage; AI administrators see everyone's (graph, pivot and
  list).
* Daily limits per user and per company, in tokens or estimated cost, are
  checked before each call. A call over the limit is refused with a clear
  message and logged as blocked.
* Logging the text sent and the answers is a setting and is off by default.
* A daily cron removes logs older than the number of days you set.

Prompt templates
================

Reusable prompts per feature: a system prompt and a user message with
``{{ placeholders }}``. Placeholders are filled in as plain text and nothing
in a template is evaluated.

Built-in features
=================

* **Editor**: with *Use my provider for Odoo's built-in AI text features*
  on, the editor's text generation route uses your default chat model instead
  of Odoo's service. The contract does not change, so the callers of that
  route (the AI translation of the editor in debug mode, and the website
  configurator's text generation) use your provider too. The editor gets a
  **Write with AI** command (type ``/``): describe the text, refine it, then
  insert it.
* **AI Assistant in Discuss**: every AI user gets a chat with the AI
  Assistant (also under *AI > AI Assistant*). It answers with the read-only
  tools, so it only finds records the user is allowed to see. Answers are
  computed in the background with a typing indicator, so sending a message
  never waits for the AI. Limits apply, and errors are shown in the chat.

Security
========

* **AI / User**: uses the AI features and sees their own usage.
* **AI / Administrator**: providers, keys, models, tools, prompts, limits,
  privacy rules, the pause and the usage of all users. Settings administrators are AI administrators.

Configuration
=============

#. *AI > Configuration > Providers*: create a provider, pick the provider
   type, type the key (none for a local server), then click **Test
   Connection** and **Fetch Models**.
#. Check the capabilities and prices of the models.
#. *Settings > General Settings > AI*: set the default models, a backup model,
   the limits and the privacy option.
#. *AI > Configuration > Privacy Rules*: add what the AI may not see, if any.
#. Give users the *AI / User* access.

What was verified
=================

The adapters follow the providers' public API documentation:

* OpenAI Chat Completions: https://developers.openai.com/api/reference/resources/chat
* Anthropic Messages: https://platform.claude.com/docs/en/api/messages
* Google Gemini generateContent: https://aistudio.google.com/api-reference/generate-content
* Azure OpenAI v1 API: https://learn.microsoft.com/en-us/azure/foundry/openai/api-version-lifecycle

No real provider was called during development. Every flow was tested
against local mock servers that follow these formats:

* chat, streaming, tool calls, JSON output, images and embeddings for
  OpenAI compatible, Anthropic, Gemini and Azure OpenAI (both route styles)
* retries on 429, and errors from the provider
* the daily limits

Check the connection with your own provider and key before you rely on it.

Limits
======

* Website features that call Odoo's text service directly (theme
  suggestions, placeholder texts of the configurator) still use Odoo's
  service.
* Anthropic has no embeddings API: set an embeddings model of another
  provider.
* Costs are estimates from the prices you enter, in USD.

Provider names are trademarks of their owners and are used only to say which
APIs the module can connect to.

AI changes and undo
===================

*AI > AI Changes* keeps each record the AI created, changed or deleted with the
record tools, whoever called them (an agent once the user confirmed, an AI app,
a tool test), with the values before and after. Users see their own changes, AI
administrators all of them; values of fields the reader may not see stay out.

**Undo** takes a change back with the rights of the user who asks:

* a changed record gets its old values, unless someone changed these fields
  since; its other fields are kept
* a created record is deleted, unless someone changed it since
* several changes can be undone together, the last one first: all or none
* a deleted record cannot be restored, but its values stay readable. Lines that
  were removed and fields that may hold a secret cannot be undone either
* emails already sent and calls to other services are not taken back

Old changes are removed after 90 days (a setting).

Test a tool
===========

**Test** on the form of a tool runs it as the AI would, with your own access
rights, and shows the result and the duration. *Undo the Changes*, on by
default, takes back what it saves in Odoo and sends no email of Odoo. Numbers
taken from a sequence and calls to other services are not taken back; a tool of
an outside MCP server runs only after you tick *Run it for real*.

Credits
=======

Author: Odoo Mates
