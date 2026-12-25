import hashlib
import logging

from odoo import api, fields, models
from odoo.tools import SQL, sql

from .article_text import article_passages, search_form, search_words

_logger = logging.getLogger(__name__)

ARTICLE = 'om.knowledge.article'
INDEX_BATCH = 50
# passages of each list that are merged
CANDIDATES = 40
# articles read directly because their passages are not ready, or never will be (private ones)
MAX_DIRECT = 30
# words found in more than this share of the passages are left out of a long question
COMMON = 0.2
MIN_WORDS = 4
# the title, the heading and the text do not count the same: {text, -, heading, title}
WEIGHTS = '{0.3, 0.3, 0.6, 1.0}'


class OmAiKnowledgePassage(models.Model):
    """The text of the articles cut into passages, for the search of the AI.
    A scheduled action keeps them up to date. They say nothing about who may
    read them: each search asks the articles. Nobody has access to this table."""
    _name = 'om.ai.knowledge.passage'
    _description = 'Knowledge Passage for the AI'
    _order = 'article_id, sequence'
    _rec_name = 'section'

    article_id = fields.Many2one(ARTICLE, required=True, index=True, ondelete='cascade')
    sequence = fields.Integer()
    section = fields.Char()
    content = fields.Text()
    content_hash = fields.Char()
    # the last change of the article when it was read: another date means that the passage is old
    source_date = fields.Datetime()
    tries = fields.Integer(help='Times the embeddings model could not read this passage.')

    def init(self):
        res = super().init()
        # a type of PostgreSQL that has no field in Odoo
        if not sql.column_exists(self.env.cr, self._table, 'words'):
            self.env.cr.execute(SQL('ALTER TABLE %s ADD COLUMN words tsvector', SQL.identifier(self._table)))
        self.env.cr.execute(SQL(
            'CREATE INDEX IF NOT EXISTS om_ai_knowledge_passage_words_idx ON %s USING gin (words)',
            SQL.identifier(self._table)))
        return res

    # ------------------------------------------------------------------
    # Keeping the passages up to date
    # ------------------------------------------------------------------
    @api.model
    def _trigger_update(self, at=None):
        cron = self.env.ref('om_ai_knowledge.ir_cron_om_ai_knowledge', raise_if_not_found=False)
        if cron:
            cron.sudo()._trigger(at=at)

    @api.model
    def _sql_open(self):
        """The articles that may have passages: not private, not in the trash, not kept away from the AI."""
        return SQL("(a.active AND a.category IN ('workspace', 'shared') AND a.om_ai_excluded IS NOT TRUE)")

    @api.model
    def _sql_ready(self):
        """Whether the passages of an article are those of its text today."""
        return SQL("""EXISTS (SELECT 1 FROM om_ai_knowledge_passage p
                               WHERE p.article_id = a.id AND p.source_date IS NOT DISTINCT FROM a.write_date)""")

    @api.model
    def _remove_closed(self):
        """Delete the passages, and with them the embeddings, of the articles
        that became private, were kept away from the AI or went to the trash."""
        self.env[ARTICLE].flush_model()
        self.env.cr.execute(SQL(
            'DELETE FROM om_ai_knowledge_passage p USING om_knowledge_article a WHERE a.id = p.article_id AND NOT %s',
            self._sql_open()))

    @api.model
    def _cron_update(self):
        """Read the articles that changed, then embed the new passages."""
        Cron = self.env['ir.cron']
        self._remove_closed()
        Cron._commit_progress(remaining=self._count_old())
        while article_ids := self._next_old():
            self.env[ARTICLE].sudo().browse(article_ids)._om_ai_index()
            time_left = Cron._commit_progress(len(article_ids))
            self.env.invalidate_all()
            if not time_left:
                self._trigger_update()
                return
        retry_at = self.env['om.ai.knowledge.vector']._update()
        if retry_at:
            self._trigger_update(at=retry_at)

    @api.model
    def _count_old(self):
        self.env.cr.execute(SQL('SELECT count(*) FROM om_knowledge_article a WHERE %s AND NOT %s',
                                self._sql_open(), self._sql_ready()))
        return self.env.cr.fetchone()[0]

    @api.model
    def _next_old(self):
        self.env[ARTICLE].flush_model()
        self.env.cr.execute(SQL(
            'SELECT a.id FROM om_knowledge_article a WHERE %s AND NOT %s ORDER BY a.write_date DESC, a.id LIMIT %s',
            self._sql_open(), self._sql_ready(), INDEX_BATCH))
        return [row[0] for row in self.env.cr.fetchall()]

    @api.model
    def _replace(self, article):
        """Write the passages of an article. Those whose text did not change
        stay, with their embeddings."""
        rows = []
        seen = {}
        for section, content in article_passages(article.body):
            content = content.replace('\0', '')
            key = hashlib.sha256('\0'.join((article.name or '', section, content)).encode()).hexdigest()
            seen[key] = seen.get(key, 0) + 1
            rows.append(('%s-%s' % (key, seen[key]), section, content))
        cr = self.env.cr
        cr.execute(SQL('DELETE FROM om_ai_knowledge_passage WHERE article_id = %s AND content_hash != ALL(%s)',
                       article.id, [row[0] for row in rows]))
        cr.execute(SQL('SELECT content_hash FROM om_ai_knowledge_passage WHERE article_id = %s', article.id))
        kept = {row[0] for row in cr.fetchall()}
        title = search_form(article.name)
        new = [SQL('(%s, %s, %s, %s, %s, %s)', article.id, index, section, content, key,
                   self._sql_words(title, search_form(section), search_form(content)))
               for index, (key, section, content) in enumerate(rows) if key not in kept]
        if new:
            cr.execute(SQL('INSERT INTO om_ai_knowledge_passage (article_id, sequence, section, content, content_hash, '
                           'words) VALUES %s', SQL(', ').join(new)))
        # the date comes from the database: it keeps its microseconds, and is the one of the text just read
        cr.execute(SQL(
            """UPDATE om_ai_knowledge_passage p
                  SET source_date = a.write_date, sequence = array_position(%s, p.content_hash::text) - 1
                 FROM om_knowledge_article a
                WHERE a.id = p.article_id AND a.id = %s""",
            [row[0] for row in rows], article.id))

    @api.model
    def _sql_words(self, title, section, content):
        return SQL("""setweight(to_tsvector('simple', %s), 'A') || setweight(to_tsvector('simple', %s), 'B')
                      || setweight(to_tsvector('simple', %s), 'D')""", title, section, content)

    # ------------------------------------------------------------------
    # Search
    # ------------------------------------------------------------------
    @api.model
    def _find(self, question, articles, by_title=True):
        """The passages that answer a question best, the best first.

        :param articles: query of the articles the user may read and the AI may
            see; nothing else is looked at
        :param by_title: False when the titles are kept away from the AI
        :return: list of dict article_id, sequence, section, content
        """
        self.env[ARTICLE].flush_model()
        allowed = SQL('SELECT a.id, a.write_date FROM om_knowledge_article a WHERE a.id IN %s', articles.subselect())
        words = self._telling_words(search_words(question))
        found = {}
        by_words = self._find_words(words, allowed, by_title, found) if words else []
        by_meaning = self.env['om.ai.knowledge.vector']._find(question, allowed, found) if by_title else []
        scores = {}
        for ranking in (by_words, by_meaning):
            for rank, key in enumerate(ranking):
                scores[key] = scores.get(key, 0) + 1 / (60 + rank)
        return [found[key] for key in sorted(scores, key=lambda key: (-scores[key], key))]

    @api.model
    def _telling_words(self, words):
        """The rarest words of the question first, without those most passages
        have: they cost time and say little."""
        if len(words) <= MIN_WORDS:
            return words
        self.env.cr.execute(SQL(
            """SELECT (SELECT count(*) FROM om_ai_knowledge_passage p WHERE p.words @@ to_tsquery('simple', word)),
                      (SELECT count(*) FROM om_ai_knowledge_passage)
                 FROM unnest(%s) WITH ORDINALITY AS q(word, number) ORDER BY number""",
            [word for word, _weight in words]))
        counted = sorted(zip(self.env.cr.fetchall(), words, strict=True), key=lambda item: item[0][0])
        return [word for index, ((count, total), word) in enumerate(counted)
                if index < MIN_WORDS or count <= COMMON * total]

    @api.model
    def _read_directly(self, words, allowed):
        """The passages of the articles that have none in the table: private
        ones the user opened to the AI, and those that changed a moment ago."""
        patterns = ['%%%s%%' % query.removesuffix(':*') for query, _weight in words[:MIN_WORDS]]
        self.env.cr.execute(SQL(
            """WITH allowed AS MATERIALIZED (%s)
               SELECT a.id, a.name, a.body
                 FROM om_knowledge_article a
                WHERE a.id IN (SELECT id FROM allowed) AND NOT %s
             ORDER BY (SELECT sum(3 * (a.name ILIKE word)::int + (a.body ILIKE word)::int)
                         FROM unnest(%s) AS word) DESC NULLS LAST, a.write_date DESC
                LIMIT %s""", allowed, self._sql_ready(), patterns, MAX_DIRECT))
        return [(article_id, index, name or '', section, content)
                for article_id, name, body in self.env.cr.fetchall()
                for index, (section, content) in enumerate(article_passages(body))]

    @api.model
    def _find_words(self, words, allowed, by_title, found):
        """Keys of the passages with the words of the question. A word that few
        passages have counts more, whatever the language."""
        direct = self._read_directly(words, allowed)
        queries = [query for query, _weight in words]
        if not by_title:
            # word:*BD looks into the headings and the text only
            queries = ['%sBD' % (query if ':' in query else '%s:' % query) for query in queries]
        columns = [list(column) for column in zip(*(
            (-1 - number, search_form(name), search_form(section), search_form(content))
            for number, (_article_id, _index, name, section, content) in enumerate(direct)), strict=True)] or [[]] * 4
        self.env.cr.execute(SQL(
            """
            WITH allowed AS MATERIALIZED (%(allowed)s),
            question AS (
                SELECT number, to_tsquery('simple', word) AS query, weight
                  FROM unnest(%(queries)s::text[], %(weights)s::float[]) WITH ORDINALITY AS q(word, weight, number)
            ),
            direct AS MATERIALIZED (
                SELECT d.id, %(words)s AS words
                  FROM unnest(%(ids)s::int[], %(titles)s::text[], %(sections)s::text[], %(contents)s::text[])
                       AS d(id, title, section, content)
            ),
            hit AS MATERIALIZED (
                SELECT p.id, q.number, q.weight, ts_rank(%(ranks)s, p.words, q.query) AS rank
                  FROM question q
                  JOIN om_ai_knowledge_passage p ON p.words @@ q.query
                  JOIN allowed a ON a.id = p.article_id AND a.write_date IS NOT DISTINCT FROM p.source_date
             UNION ALL
                SELECT d.id, q.number, q.weight, ts_rank(%(ranks)s, d.words, q.query) AS rank
                  FROM question q
                  JOIN direct d ON d.words @@ q.query
            ),
            rarity AS (
                SELECT number, ln(1 + (SELECT count(DISTINCT id) FROM hit)::float / count(*)) AS value
                  FROM hit
              GROUP BY number
            ),
            best AS (
                SELECT hit.id, sum(hit.rank * hit.weight * rarity.value) AS score
                  FROM hit JOIN rarity USING (number)
              GROUP BY hit.id
              ORDER BY score DESC, hit.id DESC
                 LIMIT %(limit)s
            )
            SELECT best.id, p.article_id, p.sequence, p.section, p.content
              FROM best LEFT JOIN om_ai_knowledge_passage p ON p.id = best.id
          ORDER BY best.score DESC, best.id DESC
            """,
            allowed=allowed, queries=queries, weights=[weight for _query, weight in words], ranks=WEIGHTS,
            words=SQL("""setweight(to_tsvector('simple', d.title), 'A')
                         || setweight(to_tsvector('simple', d.section), 'B')
                         || setweight(to_tsvector('simple', d.content), 'D')"""),
            ids=columns[0], titles=columns[1], sections=columns[2], contents=columns[3], limit=CANDIDATES))
        keys = []
        for key, article_id, sequence, section, content in self.env.cr.fetchall():
            if key < 0:
                article_id, sequence, _name, section, content = direct[-1 - key]
            found[key] = {'article_id': article_id, 'sequence': sequence, 'section': section or '',
                          'content': content or ''}
            keys.append(key)
        return keys
