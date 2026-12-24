import logging
import math
import time
from array import array
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL, sql

from .om_ai_knowledge_passage import ARTICLE, CANDIDATES

_logger = logging.getLogger(__name__)

EMBED_BATCH = 32
# passages picked by their signature, then compared exactly
SHORT_LIST = 400
# seconds without a question to an embeddings model that did not answer
SILENCE = 600
_silent_until = {}


class OmAiKnowledgeVector(models.Model):
    """The meaning of a passage, as the embeddings model of a company sees it.
    Companies may use different models: each has its own vectors."""
    _name = 'om.ai.knowledge.vector'
    _description = 'Meaning of a Knowledge Passage'
    _rec_name = 'model_key'

    passage_id = fields.Many2one('om.ai.knowledge.passage', required=True, ondelete='cascade')
    # the vectors of two models cannot be compared
    model_key = fields.Char(required=True)

    _passage_model_unique = models.Constraint('UNIQUE(model_key, passage_id)', 'A passage has one vector per model.')
    _passage_idx = models.Index('(passage_id)')

    def init(self):
        res = super().init()
        if not sql.column_exists(self.env.cr, self._table, 'vector'):
            # vector: floats of 4 bytes, of length 1; signature: their signs, compared quickly by PostgreSQL
            self.env.cr.execute(SQL('ALTER TABLE %s ADD COLUMN vector bytea, ADD COLUMN signature varbit',
                                    SQL.identifier(self._table)))
        return res

    # ------------------------------------------------------------------
    # Which model, for which company
    # ------------------------------------------------------------------
    @api.model
    def _company_model(self, company):
        """The embeddings model of a company, or an empty recordset."""
        model = company.sudo().om_ai_embeddings_model_id
        if model.active and model.provider_id.active and model.provider_id.api_type != 'anthropic':
            return model
        return model.browse()

    @api.model
    def _model_key(self, model):
        return '%s:%s' % (model.id, model.model_id)

    @api.model
    def _models_to_feed(self):
        """{key: company}: each embeddings model in use, with the company that
        asks it. A company whose AI is paused asks nothing."""
        result = {}
        paused = self.env['om.ai']._ai_paused_companies()
        for company in self.env['res.company'].sudo().search([('om_ai_embeddings_model_id', '!=', False)], order='id'):
            model = self._company_model(company)
            if model:
                key = self._model_key(model)
                if company not in paused:
                    result[key] = result.get(key) or company
                else:
                    result.setdefault(key, None)
        return result

    # ------------------------------------------------------------------
    # Embedding, in the background
    # ------------------------------------------------------------------
    @api.model
    def _update(self):
        """Embed the passages that have no vector. Return when to try again
        what could not be done now, or None."""
        feeds = self._models_to_feed()
        self.env.cr.execute(SQL('DELETE FROM om_ai_knowledge_vector WHERE model_key != ALL(%s)', list(feeds)))
        delays = [self.with_company(company)._embed_new(key) for key, company in feeds.items() if company]
        delay = max(delays, default=0)
        return fields.Datetime.now() + timedelta(hours=delay) if delay else None

    @api.model
    def _open_to_provider(self):
        """The articles whose text may be sent to an embeddings model, as SQL on
        their ids, or None: the privacy rules hold here too."""
        Tool = self.env['om.ai.tool'].sudo()
        Article = self.env[ARTICLE].sudo()
        if Tool._ai_model_blocked(ARTICLE) or any(Tool._ai_field_rule(Article, name) for name in ('name', 'body')):
            return None
        return Article._search(Tool._ai_scope(Article)).subselect()

    @api.model
    def _embed_new(self, key):
        """Embed with the model of the current company. Return the number of
        hours to wait after a problem, 0 when all is done or the AI is paused."""
        engine = self.env['om.ai'].sudo()
        model = self._company_model(self.env.company)
        scope = self._open_to_provider()
        self.env.cr.execute(SQL(
            """DELETE FROM om_ai_knowledge_vector v USING om_ai_knowledge_passage p
                WHERE p.id = v.passage_id AND v.model_key = %s AND %s""",
            key, SQL('p.article_id NOT IN %s', scope) if scope else SQL('TRUE')))
        while scope and (batch := self._next_passages(key, scope)):
            if engine._ai_pause_message():
                return 0
            try:
                engine._ai_check_limits('knowledge')
            except UserError:
                return 1
            try:
                vectors = [self._pack(vector) for vector in engine._ai_embed(
                    [text for _id, _tries, text in batch], model=model, feature='knowledge')]
                if len(vectors) != len(batch):
                    raise ValueError('%s vectors for %s texts' % (len(vectors), len(batch)))
            except (UserError, ValueError, TypeError, OverflowError) as error:
                _logger.info('Articles not embedded, to be tried again: %s', error)
                self.env.cr.execute(SQL('UPDATE om_ai_knowledge_passage SET tries = COALESCE(tries, 0) + 1 '
                                        'WHERE id = ANY(%s)', [row[0] for row in batch]))
                self.env['ir.cron']._commit_progress()
                return min(batch[0][1] + 1, 24)
            self.env.cr.execute(SQL(
                'INSERT INTO om_ai_knowledge_vector (passage_id, model_key, vector, signature) VALUES %s',
                SQL(', ').join(SQL('(%s, %s, %s, %s::varbit)', row[0], key, vector.tobytes(), self._signature(vector))
                               for row, vector in zip(batch, vectors, strict=True))))
            if not self.env['ir.cron']._commit_progress():
                self.env['om.ai.knowledge.passage']._trigger_update()
                return 0
            scope = self._open_to_provider()
        return 0

    @api.model
    def _next_passages(self, key, scope):
        """[(id, tries, text)]: what to embed next, read again just before it is
        sent. One that failed goes alone, after the others: it may be the one
        the model does not take."""
        Passage = self.env['om.ai.knowledge.passage']
        self.env[ARTICLE].flush_model()
        self.env.cr.execute(SQL(
            """SELECT p.id, COALESCE(p.tries, 0), concat_ws(E'\n', a.name, NULLIF(p.section, ''), p.content)
                 FROM om_ai_knowledge_passage p
                 JOIN om_knowledge_article a ON a.id = p.article_id
                WHERE %s AND p.source_date IS NOT DISTINCT FROM a.write_date AND a.id IN %s
                  AND NOT EXISTS (SELECT 1 FROM om_ai_knowledge_vector v
                                   WHERE v.passage_id = p.id AND v.model_key = %s)
             ORDER BY COALESCE(p.tries, 0), p.id
                LIMIT %s""", Passage._sql_open(), scope, key, EMBED_BATCH))
        rows = self.env.cr.fetchall()
        return rows[:1] if rows and rows[0][1] else [row for row in rows if not row[1]]

    @api.model
    def _pack(self, vector):
        """The vector brought to length 1, so that a product is a similarity."""
        length = math.sqrt(math.fsum(value * value for value in vector))
        if not length or not math.isfinite(length):
            raise ValueError('not a vector')
        return array('f', (value / length for value in vector))

    @api.model
    def _signature(self, vector):
        return ''.join('1' if value > 0 else '0' for value in vector)

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------
    @api.model
    def _find(self, question, allowed, found):
        """Keys of the passages closest to the question; nothing without an
        embeddings model, or when it does not answer."""
        model = self._company_model(self.env.company)
        if not model:
            return []
        key = self._model_key(model)
        silent = (self.env.cr.dbname, key)
        if _silent_until.get(silent, 0) > time.monotonic():
            return []
        self.env.cr.execute(SQL('SELECT 1 FROM om_ai_knowledge_vector WHERE model_key = %s LIMIT 1', key))
        if not self.env.cr.fetchone():
            return []
        engine = self.env['om.ai'].sudo()
        try:
            engine._ai_check_limits('knowledge')
        except UserError:
            return []
        try:
            vector = self._pack(engine._ai_embed(question, model=model, feature='knowledge'))
        except (UserError, ValueError, TypeError, OverflowError) as error:
            _logger.info('Articles searched by words only: %s', error)
            _silent_until[silent] = time.monotonic() + SILENCE
            return []
        return self._closest(key, vector, allowed, found)

    @api.model
    def _closest(self, key, vector, allowed, found):
        signature = self._signature(vector)
        self.env.cr.execute(SQL(
            """WITH allowed AS MATERIALIZED (%s)
               SELECT p.id, p.article_id, p.sequence, p.section, p.content, v.vector
                 FROM om_ai_knowledge_vector v
                 JOIN om_ai_knowledge_passage p ON p.id = v.passage_id
                 JOIN allowed a ON a.id = p.article_id AND a.write_date IS NOT DISTINCT FROM p.source_date
                WHERE v.model_key = %s AND length(v.signature) = %s
             ORDER BY CASE WHEN length(v.signature) = %s THEN bit_count(v.signature # %s::varbit) END, p.id
                LIMIT %s""", allowed, key, len(signature), len(signature), signature, SHORT_LIST))
        scored = []
        for row in self.env.cr.fetchall():
            score = math.sumprod(vector, array('f', bytes(row[5])))
            if score > 0:
                scored.append((-score, row[0], row))
        scored.sort(key=lambda item: item[:2])
        keys = []
        for _score, passage_id, row in scored[:CANDIDATES]:
            found[passage_id] = {'article_id': row[1], 'sequence': row[2], 'section': row[3] or '',
                                 'content': row[4] or ''}
            keys.append(passage_id)
        return keys
