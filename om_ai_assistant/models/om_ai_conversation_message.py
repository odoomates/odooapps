import copy
import json
import logging
import re
import time
from datetime import timedelta
from functools import partial

from markupsafe import Markup

from odoo import api, fields, models, modules
from odoo.exceptions import AccessError, MissingError, UserError
from odoo.http.retrying import retrying
from odoo.tools import format_datetime

from odoo.addons.om_ai.models.om_ai_chat_job import markdown_to_html

from .om_ai_tool import SCREEN_ERRORS

_logger = logging.getLogger(__name__)

FEATURE = 'assistant_panel'
MAX_STEPS = 8
MAX_PROPOSALS = 10
MAX_OUTPUT = 20000
# characters of the earlier questions and answers, and of all tool results, sent again
HISTORY_CHARS = 24000
HISTORY_ANSWER = 4000
RESULTS_CHARS = 100000
MAX_SOURCES = 12
# seconds between two pieces of an answer sent to the browser
STREAM_EVERY = 0.4
LOST_AFTER = timedelta(minutes=15)
SLOW_AFTER = timedelta(seconds=60)
LINK = re.compile(r'!?\[([^\]\n]*)\]\(\s*([^)\s]*)[^)\n]*\)')
RECORD_LINK = re.compile(r'odoo:([a-z0-9_.]+)/(\d+)$')
# private use characters stand for the record links while the text is escaped
MARK_START, MARK_END = '\ue000', '\ue001'


class AnswerStopped(Exception):
    """The user pressed Stop, or deleted the conversation."""


class AnswerPaused(Exception):
    """The AI was paused while the answer was made: it waits."""


class OmAiConversationMessage(models.Model):
    """A question, or an answer. The answer is its own job: a scheduled action
    makes it, so no web worker waits for the AI."""
    _name = 'om.ai.conversation.message'
    _description = 'AI Conversation Message'
    _order = 'id'

    conversation_id = fields.Many2one('om.ai.conversation', required=True, readonly=True, index=True,
                                      ondelete='cascade')
    user_id = fields.Many2one(related='conversation_id.user_id', store=True, index=True)
    role = fields.Selection([('user', 'Question'), ('assistant', 'Answer')], required=True, readonly=True)
    body = fields.Text(readonly=True)
    shortcut = fields.Char(readonly=True)
    question_id = fields.Many2one('om.ai.conversation.message', readonly=True, ondelete='cascade')
    # what the browser said was on the screen, checked again each time it is used
    screen = fields.Text(readonly=True, groups=fields.NO_ACCESS)
    screen_label = fields.Char(readonly=True)
    company_id = fields.Many2one('res.company', readonly=True, ondelete='cascade')
    company_ids = fields.Char(string='Active Companies', readonly=True, groups=fields.NO_ACCESS)
    state = fields.Selection([
        ('pending', 'Waiting'),
        ('running', 'Working'),
        ('done', 'Done'),
        ('failed', 'Failed'),
        ('stopped', 'Stopped'),
    ], default='done', required=True, readonly=True, index=True)
    last_seen = fields.Datetime(readonly=True)
    error = fields.Text(readonly=True)
    sources = fields.Text(readonly=True, groups=fields.NO_ACCESS)
    model_name = fields.Char(readonly=True)
    is_backup = fields.Boolean(readonly=True)
    proposal_ids = fields.One2many('om.ai.proposal', 'message_id', readonly=True)

    # ------------------------------------------------------------------
    # Shortcuts
    # ------------------------------------------------------------------
    @api.model
    def _shortcuts(self, screen_type):
        """The ready-made questions of a form or a list: a label for the user,
        the text for the AI and the number of chatter messages it needs."""
        if screen_type == 'form':
            return {
                'summary': {
                    'label': self.env._('Summarise'), 'messages': 10,
                    'text': 'Summarise this record for me: what it is, where it stands, and what matters in the last '
                            'messages. A few short lines.'},
                'missing': {
                    'label': self.env._('What is missing?'),
                    'text': 'What is missing on this record? Look at the empty fields and tell me only those that '
                            'matter for this kind of record at its stage, and why. Do not list every empty field.'},
                'reply': {
                    'label': self.env._('Draft a reply'), 'messages': 15, 'needs_chatter': True,
                    'text': 'Write a reply to the last message that came from outside, in the language of that '
                            'message. Answer with the text of the reply only: no subject, no introduction, no '
                            'signature. Never repeat what an internal note says. When something must be decided '
                            'first, leave it in square brackets.'},
                'next': {
                    'label': self.env._('Next steps'), 'messages': 10,
                    'text': 'What should I do next on this record? At most 5 concrete steps, the most urgent first.'},
            }
        return {
            'list_summary': {
                'label': self.env._('Summarise the list'),
                'text': 'Summarise the records on my screen: how many, the main groups and what stands out. Use the '
                        'aggregate and search tools with {"on_screen": true}.'},
            'list_count': {
                'label': self.env._('Count by group'),
                'text': 'Count the records on my screen by the one or two groups that tell the most, such as the '
                        'stage, the state or the person in charge. Use count_records with {"on_screen": true}.'},
            'list_compare': {
                'label': self.env._('Compare'),
                'text': 'Compare the records on my screen: the largest and the smallest, the oldest, and the '
                        'differences that matter. Use the search and aggregate tools with {"on_screen": true}.'},
        }

    # ------------------------------------------------------------------
    # The queue
    # ------------------------------------------------------------------
    @api.model
    def _add_question(self, conversation, text, screen, shortcut, company, label=False):
        """Called as superuser: users only read these records."""
        question = self.create({
            'conversation_id': conversation.id, 'role': 'user', 'body': text, 'shortcut': shortcut or False,
            'screen': json.dumps(screen) if screen else False, 'screen_label': label, 'company_id': company.id,
            'company_ids': json.dumps(self.env.companies.ids),
        })
        answer = self.create({
            'conversation_id': conversation.id, 'role': 'assistant', 'state': 'pending', 'question_id': question.id,
            'shortcut': shortcut or False, 'company_id': company.id, 'last_seen': fields.Datetime.now(),
        })
        conversation.sudo().last_date = fields.Datetime.now()
        self._trigger_queue()
        return answer

    @api.model
    def _trigger_queue(self):
        self.env.ref('om_ai_assistant.ir_cron_om_ai_assistant').sudo()._trigger()

    def _pending_domain(self):
        """The questions to answer now: those of a company whose AI is paused wait."""
        return [('state', '=', 'pending'), ('company_id', 'not in', self.env['om.ai']._ai_paused_companies().ids)]

    def _cron_process(self):
        # only one run at a time: an answer still marked as running lost its worker
        self.search([('state', '=', 'running')])._mark_lost()
        Cron = self.env['ir.cron']
        Cron._commit_progress(remaining=self.search_count(self._pending_domain()))
        while job := self.search(self._pending_domain(), limit=1):
            if self._retrying(job._claim):
                job._process()
            if not Cron._commit_progress(1):
                break
        if self.search_count(self._pending_domain(), limit=1):
            self._trigger_queue()

    def _claim(self):
        """Take a question of the queue, unless it was stopped or deleted meanwhile."""
        self.env.invalidate_all()
        answer = self.exists()
        if not answer or answer.state != 'pending':
            return False
        answer.write({'state': 'running', 'last_seen': fields.Datetime.now()})
        return True

    def _mark_lost(self):
        self.write({'state': 'failed', 'error': self.env._('The answer was interrupted. Please ask again.')})

    @api.model
    def _commit(self):
        """Free the transaction between two steps: a call to the AI may take
        minutes, and what other users did meanwhile must be seen."""
        if modules.module.current_test:
            self.env.flush_all()
        else:
            self.env['ir.cron']._commit_progress()
        self.env.invalidate_all()

    @api.model
    def _retrying(self, write):
        """Write and commit; again when the user stopped the answer at that moment."""
        if modules.module.current_test:
            return write()
        return retrying(write, self.env, close_on_commit=False)

    def _process(self):
        """Make the answer, as the user who asked."""
        self.ensure_one()
        worker = self.with_env(self._user_env())
        parts = []
        try:
            values = worker._answer(parts)
        except AnswerStopped:
            self._finish({'state': 'stopped', 'body': ''.join(parts).strip() or False})
            return
        except AnswerPaused:
            if self.env['om.ai']._ai_pause_message(self.company_id):
                self._finish({'state': 'pending', 'last_seen': fields.Datetime.now()})
                return
            # another company, or the pause just ended: waiting would run in circles
            values = {'state': 'failed', 'error': worker.env['om.ai']._ai_pause_message() or self.env._(
                'The answer was interrupted. Please ask again.')}
        except (UserError, AccessError, MissingError) as error:
            values = {'state': 'failed', 'error': str(error.args[0] if error.args else error)}
        except Exception:
            _logger.exception('The AI assistant panel failed')
            if not modules.module.current_test:
                self.env.cr.rollback()
            values = {'state': 'failed',
                      'error': self.env._('Sorry, something went wrong. Please try again later.')}
        self._finish(values)

    def _finish(self, values):
        self._commit()
        self._retrying(partial(self._write_end, values))

    def _write_end(self, values):
        """Write the end of an answer. Nothing half done is left of one that was
        stopped, or that waits for the end of a pause."""
        self.env.invalidate_all()
        answer = self.exists()
        if not answer or answer.state not in ('running', 'stopped'):
            return
        if answer.state == 'stopped':
            values = {'body': values.get('body')}
        if answer.state == 'stopped' or values['state'] == 'pending':
            answer.proposal_ids.unlink()
        answer.write(values)
        answer._notify_browser('om_ai_assistant/answer', {})

    def _notify_browser(self, kind, values):
        self.user_id._bus_send(kind, {'id': self.id, 'conversation_id': self.conversation_id.id, **values})

    def _user_env(self):
        """The environment of the user who asked, with the companies that were active then."""
        self.ensure_one()
        answer = self.sudo()
        user = answer.user_id
        question = answer.question_id or answer
        chosen = json.loads(question.company_ids or '[]')
        allowed = [company.id for company in user.company_ids if company.id in chosen]
        company = answer.company_id if answer.company_id in user.company_ids else user.company_id
        ids = [company.id, *(company_id for company_id in allowed if company_id != company.id)]
        return self.with_user(user).with_context(
            allowed_company_ids=ids, lang=user.lang, tz=user.tz, om_ai_assistant=True).env

    # ------------------------------------------------------------------
    # The answer
    # ------------------------------------------------------------------
    def _answer(self, parts):
        """Let the AI use the tools until it answers. Like _ai_run_agent of the
        engine, with a stop between two steps, the text sent while it is
        written, and changes kept as proposals."""
        self.env['om.ai']._ai_check_access()
        question = self.sudo().question_id
        screen = json.loads(question.screen) if question.screen else None
        worker = self.with_context(om_ai_screen=screen) if screen and screen['type'] == 'list' else self
        engine = worker.env['om.ai']
        messages = worker._conversation(question, screen)
        tools = worker._tools()
        spec = worker._tools_spec(tools)
        by_code = {tool.code: tool for tool in tools.sudo()}
        sources = [{'model': screen['model'], 'id': screen['res_id']}] if screen and screen['type'] == 'form' else []
        made = 0
        for step in range(1, MAX_STEPS + 1):
            self._checkpoint()
            del parts[:]
            result = worker._ask_engine(engine, messages, spec if step < MAX_STEPS else None, parts, step)
            engine = engine._ai_follow(result)
            if not result['tool_calls'] or step == MAX_STEPS:
                break
            messages.append({'role': 'assistant', 'content': result['text'], 'tool_calls': result['tool_calls']})
            for call in result['tool_calls']:
                tool = by_code.get(call['name'])
                if not tool:
                    output = {'error': 'Unknown tool %s.' % call['name']}
                elif tool.read_only:
                    output = tool.with_env(worker.env)._execute(call['arguments'])
                    sources += worker._sources_of(tool, call['arguments'], output)
                elif made >= MAX_PROPOSALS:
                    output = {'error': 'At most %s changes per answer.' % MAX_PROPOSALS}
                else:
                    output = worker.env['om.ai.proposal']._propose(self, tool.with_env(worker.env), call['arguments'])
                    made += 'error' not in output
                messages.append({
                    'role': 'tool', 'tool_call_id': call['id'], 'name': call['name'],
                    'content': json.dumps(output, ensure_ascii=False, default=str)[:MAX_OUTPUT]})
            self._trim_results(messages)
        text = (result['text'] or '').strip()
        if not text:
            text = self.env._('Here is what I suggest. Nothing is changed until you apply it.') if made else \
                self.env._('(no answer)')
        return {'state': 'done', 'body': text, 'error': False, 'sources': json.dumps(self._unique(sources)),
                'model_name': result['model'], 'is_backup': result['backup']}

    def _checkpoint(self):
        """Between two steps: save, then see whether to go on."""
        self._commit()
        self._retrying(self.sudo()._touch)
        self.env.invalidate_all()
        if self.env['om.ai']._ai_pause_message():
            raise AnswerPaused

    def _touch(self):
        self.env.invalidate_all()
        answer = self.exists()
        if not answer or answer.state != 'running':
            raise AnswerStopped
        answer.last_seen = fields.Datetime.now()

    def _ask_engine(self, engine, messages, spec, parts, step):
        live = None if modules.module.current_test else self._live_writer(parts, step)
        started = time.monotonic()
        try:
            return engine._ai_chat(messages, tools=spec or None, feature=FEATURE, stream=bool(live), on_delta=live)
        except AnswerStopped:
            self._log_stopped(engine, messages, parts, started)
            raise
        except UserError:
            if engine._ai_pause_message():
                raise AnswerPaused from None
            raise

    def _log_stopped(self, engine, messages, parts, started):
        """A stopped answer was paid for: its tokens are estimated, so that the
        limits hold."""
        model = engine._ai_get_model('chat')
        sent = sum(len(message.get('content') or '') for message in messages) // 4
        written = sum(map(len, parts)) // 4
        engine._ai_log({
            'feature': FEATURE, 'provider_id': model.provider_id.id, 'model_id': model.id,
            'model_name': model.model_id, 'prompt_tokens': sent, 'completion_tokens': written,
            'total_tokens': sent + written, 'cost': model._estimate_cost(sent, written),
            'duration': time.monotonic() - started,
            'error': self.env._('Stopped by the user: the tokens are an estimate.')})

    def _live_writer(self, parts, step):
        """Send the text to the browser while the AI writes it, with a cursor of
        its own: the transaction of the answer stays as it is."""
        self.ensure_one()
        answer_id, uid, registry = self.id, self.env.uid, self.env.registry
        conversation_id = self.sudo().conversation_id.id
        sent = {'time': time.monotonic(), 'chars': 0}

        def write(piece):
            parts.append(piece)
            now = time.monotonic()
            if now - sent['time'] < STREAM_EVERY:
                return
            text = ''.join(parts)
            with registry.cursor() as cr:
                env = api.Environment(cr, uid, {})
                if env['om.ai.conversation.message'].sudo().browse(answer_id).exists().state != 'running':
                    raise AnswerStopped
                env.user._bus_send('om_ai_assistant/text', {
                    'id': answer_id, 'conversation_id': conversation_id, 'step': step,
                    'offset': sent['chars'], 'text': text[sent['chars']:]})
            sent.update(time=now, chars=len(text))
        return write

    # ------------------------------------------------------------------
    # What is sent to the AI
    # ------------------------------------------------------------------
    def _tools(self):
        """The tools that read, and those whose changes can be shown before they are made."""
        Tool = self.env['om.ai.tool']
        engine_model = self.env['om.ai']._ai_get_model('chat')
        if not self.env.company.sudo().om_ai_assistant_tools or not engine_model.cap_tools:
            return Tool
        methods = self.env['om.ai.proposal']._methods()
        writers = Tool._get_available(read_only=False)
        writers = writers.filtered(lambda tool: tool.sudo().method in methods)
        return Tool._get_available(read_only=True) | writers

    def _tools_spec(self, tools):
        spec = tools._to_spec()
        for tool, item in zip(tools.sudo(), spec, strict=True):
            if tool.read_only:
                continue
            item['description'] += ' The user sees the change and decides: nothing is saved by this call.'
            if tool.method == '_ai_tool_post_message':
                item['description'] = 'Add an internal note in the chatter of a record. The user sees it and decides.'
                item['parameters'] = copy.deepcopy(item['parameters'])
                item['parameters'].get('properties', {}).pop('kind', None)
        return spec

    def _conversation(self, question, screen):
        now = fields.Datetime.now()
        prompt = self.env['om.ai.prompt']._get_by_code('assistant_panel')
        messages = [message for message in prompt._render({
            'user': self.env.user.name,
            'company': self.env.company.name,
            'date': format_datetime(self.env, now, dt_format='EEEE yyyy-MM-dd HH:mm', lang_code='en_US'),
            'tz': self.env.user.tz or 'UTC',
            'lang': self.env.lang or '',
        }) if message['role'] == 'system']
        messages += self._history(question)
        shortcut = self._shortcuts(screen['type']).get(question.shortcut) if screen and question.shortcut else None
        text = shortcut['text'] if shortcut else question.body
        if screen:
            try:
                data = self.env['om.ai.tool']._ai_screen_data(screen, (shortcut or {}).get('messages', 0))
            except SCREEN_ERRORS as error:
                raise UserError(str(error.args[0] if error.args else error)) from None
            text = '%s\n\n%s' % (self.env['om.ai.tool']._ai_fenced(data), text)
        messages.append({'role': 'user', 'content': text})
        return messages

    def _history(self, question):
        """The questions and answers before this one; the oldest are left out
        when they do not all fit."""
        earlier = self.sudo().search([('conversation_id', '=', question.conversation_id.id),
                                      ('id', '<', question.id)], order='id desc', limit=60)
        room = HISTORY_CHARS
        kept = []
        for message in earlier.with_env(self.env):
            text = message._history_text()
            room -= len(text)
            if room < 0:
                break
            kept.append({'role': message.role, 'content': text})
        while kept and kept[-1]['role'] == 'assistant':
            kept.pop()
        return kept[::-1]

    def _history_text(self):
        row = self.sudo()
        text = (row.body or '')[:HISTORY_ANSWER]
        if row.role == 'user':
            if row.screen:
                info = self.env['om.ai.tool']._ai_screen_info(json.loads(row.screen))
                if info['allowed']:
                    data = {'screen_then': '%s %s' % (info['model_label'], info['name'])}
                    text = '%s\n%s' % (self.env['om.ai.tool']._ai_fenced(data), text)
            return text
        notes = [proposal.with_env(self.env)._history_text() for proposal in row.proposal_ids]
        if row.state in ('failed', 'stopped'):
            notes.append('(no complete answer)')
        return '\n'.join(filter(None, [text, *notes])) or '(no answer)'

    @staticmethod
    def _trim_results(messages):
        """Drop the oldest tool results when they become too large together."""
        room = RESULTS_CHARS
        for message in reversed(messages):
            if message['role'] != 'tool':
                continue
            room -= len(message['content'])
            if room < 0:
                message['content'] = '{"note": "removed to save room: call the tool again if needed"}'

    # ------------------------------------------------------------------
    # Sources
    # ------------------------------------------------------------------
    @api.model
    def _sources_of(self, tool, arguments, output):
        """The records a read tool gave to the AI. The tool of another module that
        answers with its ``model`` and ``records`` is named like a search."""
        if not isinstance(output, dict) or output.get('error'):
            return []
        given = str((arguments or {}).get('model') or '').strip()
        model = given or str(output.get('model') or '')
        if model not in self.env:
            return []
        method = tool.sudo().method if given else '_ai_tool_search_records'
        if method in ('_ai_tool_read_record', '_ai_tool_list_attachments'):
            res_id = output.get('id') or output.get('record_id')
            return [{'model': model, 'id': res_id}] if isinstance(res_id, int) else []
        if method == '_ai_tool_search_records':
            rows = output.get('records') or []
            if len(rows) <= 5:
                return [{'model': model, 'id': row['id']} for row in rows if row.get('id')]
            return [{'model': model, 'count': output.get('total') or len(rows)}]
        if method in ('_ai_tool_count_records', '_ai_tool_aggregate_records'):
            return [{'model': model, 'count': output.get('count')}]
        return []

    @staticmethod
    def _unique(sources):
        """Each record once; a model is named without its records only when none of them is."""
        records, counts = {}, {}
        for source in sources:
            if source.get('id'):
                records.setdefault((source['model'], source['id']), source)
            else:
                counts[source['model']] = source
        return [*records.values(), *counts.values()][:MAX_SOURCES]

    def _record_names(self, pairs):
        """{(model, id): name} of the records the user may open and the AI may name."""
        Tool = self.env['om.ai.tool']
        names = {}
        for model, res_id in pairs:
            if model not in self.env or (model, res_id) in names:
                continue
            try:
                Model = Tool._ai_get_model(Tool.sudo().new({}), model)
                names[model, res_id] = Tool._ai_display_name(Tool._ai_browse(Model, [res_id]))
            except SCREEN_ERRORS:
                continue
        return names

    # ------------------------------------------------------------------
    # The panel
    # ------------------------------------------------------------------
    def _panel_data(self):
        """One message for the browser, for its own user."""
        self.ensure_one()
        row = self.sudo()
        data = {'id': self.id, 'role': row.role, 'state': row.state, 'shortcut': row.shortcut or False}
        if row.role == 'user':
            return dict(data, text=row.body or '', screen=row.screen_label or False)
        waiting = row.state == 'pending' and self.env['om.ai']._ai_pause_message(row.company_id)
        screen = json.loads(row.question_id.screen) if row.shortcut == 'reply' and row.question_id.screen else None
        return dict(
            data,
            html=str(self._render(row.body or '')),
            text=row.body or '',
            error=row.error or False,
            paused=waiting or False,
            backup=row.model_name if row.is_backup else False,
            sources=self._panel_sources(json.loads(row.sources or '[]')),
            proposals=[proposal._panel_data() for proposal in self.proposal_ids.sorted('id')]
            if row.state not in ('pending', 'running') else [],
            reply={'model': screen['model'], 'res_id': screen['res_id']}
            if screen and row.state == 'done' else False,
        )

    def _panel_sources(self, sources):
        names = self._record_names((source['model'], source['id']) for source in sources if source.get('id'))
        result = []
        for source in sources:
            label = self.env['om.ai.tool']._ai_model_label(source['model'])
            if source.get('id'):
                name = names.get((source['model'], source['id']))
                if name:
                    result.append({'model': source['model'], 'id': source['id'], 'label': label, 'name': name})
            elif source['model'] in self.env and self.env[source['model']].has_access('read'):
                count = source.get('count')
                result.append({'model': source['model'], 'id': False, 'label': label,
                               'name': self.env._('%s records', count) if count is not None else ''})
        return result

    def _render(self, text):
        """The answer as safe HTML. A link to a record opens it, when the user
        may; the address of any other link is shown, and it cannot be clicked."""
        text = text.replace(MARK_START, '').replace(MARK_END, '')
        links = [match.group(2) for match in LINK.finditer(text)]
        pairs = [(match.group(1), int(match.group(2))) for match in map(RECORD_LINK.match, links) if match]
        names = self._record_names(pairs[:50])
        anchors = []

        def replace(match):
            label, target = match.groups()
            record = RECORD_LINK.match(target)
            if not record:
                return '%s (%s)' % (label, target) if target else label
            model, res_id = record.group(1), int(record.group(2))
            name = names.get((model, res_id))
            if not name:
                return label
            anchors.append(Markup('<a href="#" class="o_om_ai_record" data-model="%s" data-id="%s">%s</a>') % (
                model, res_id, name))
            return '%s%s%s' % (MARK_START, len(anchors) - 1, MARK_END)

        # what is left of brackets inside brackets must not become a link either
        first, *others = markdown_to_html(LINK.sub(replace, text).replace('](', '] (')).split(MARK_START)
        html = first
        for part in others:
            number, _end, rest = part.partition(MARK_END)
            html += anchors[int(number)] + rest
        return html

    def poll(self):
        """The state of an answer: the browser asks when no notification comes."""
        self.ensure_one()
        self.conversation_id._check_own()
        answer = self.sudo()
        age = fields.Datetime.now() - (answer.last_seen or answer.create_date)
        if answer.state == 'running' and age > LOST_AFTER:
            answer._mark_lost()
        elif answer.state == 'pending' and age > SLOW_AFTER:
            answer.last_seen = fields.Datetime.now()
            self._trigger_queue()
        return self._panel_data()

    def stop(self):
        """Nothing more is shown or done; a call already sent to the provider may still be paid."""
        self.ensure_one()
        self.conversation_id._check_own()
        if self.state in ('pending', 'running'):
            self.sudo().state = 'stopped'
        return self._panel_data()
