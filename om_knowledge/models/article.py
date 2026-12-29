import re
from html import escape as html_escape

from odoo import SUPERUSER_ID, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command, Domain
from odoo.tools import BinaryBytes, file_open
from odoo.tools.mail import html_to_inner_content

from .article_comment import CONTEXT_SIZE, body_text
from .article_member import MEMBERS_OF_ARTICLE

PERMISSIONS = [
    ('write', 'Can edit'),
    ('read', 'Can read'),
    ('none', 'No access'),
]

CATEGORIES = [
    ('workspace', 'Workspace'),
    ('shared', 'Shared'),
    ('private', 'Private'),
]

SNIPPET_SIZE = 160
COVER_COUNT = 6
TECHNICAL_MODEL_PREFIXES = ('ir.', 'base.', 'bus.', 'res.users.', 'res.groups', 'html.', 'web.', 'auth.', 'iap.',
                            'mail.', 'discuss.', 'om.knowledge.favorite', 'om.knowledge.article.member',
                            'om.knowledge.article.link')


class OmKnowledgeArticle(models.Model):
    _name = 'om.knowledge.article'
    _description = 'Knowledge Article'
    _inherit = ['mail.thread', 'html.field.history.mixin']
    _order = 'sequence, id'
    _parent_store = True
    _rec_names_search = ['name']
    _mail_post_access = 'read'

    name = fields.Char(string='Title', tracking=True, index='trigram')
    icon = fields.Char(help='An emoji shown before the title.')
    cover_image = fields.Image(max_width=1920, max_height=1080)
    body = fields.Html(sanitize_attributes=False)
    active = fields.Boolean(default=True)
    sequence = fields.Integer(default=10)
    parent_id = fields.Many2one(
        'om.knowledge.article', string='Parent Article', index=True, ondelete='cascade')
    parent_path = fields.Char(index=True)
    child_ids = fields.One2many('om.knowledge.article', 'parent_id', string='Sub-articles')
    root_id = fields.Many2one(
        'om.knowledge.article', string='Top Article', compute='_compute_root_id', store=True, recursive=True)

    # access
    inherit_access = fields.Boolean(
        string='Same Access as Parent', default=True,
        help='The article takes the access of its parent article, and adds its own members.')
    internal_permission = fields.Selection(
        PERMISSIONS, string='Everyone in the Company', default='write', required=True,
        help='What all the internal users can do with the article.')
    member_ids = fields.One2many('om.knowledge.article.member', 'article_id', copy=True)
    eff_internal_permission = fields.Selection(
        PERMISSIONS, string='Company Access', compute='_compute_eff_access', store=True, recursive=True,
        help='The access of all the internal users, the inherited one included.')
    eff_read_user_ids = fields.Many2many(
        'res.users', 'om_knowledge_article_read_user_rel', 'article_id', 'user_id',
        string='Readers', compute='_compute_eff_access', store=True, recursive=True)
    eff_write_user_ids = fields.Many2many(
        'res.users', 'om_knowledge_article_write_user_rel', 'article_id', 'user_id',
        string='Editors', compute='_compute_eff_access', store=True, recursive=True)
    category = fields.Selection(
        CATEGORIES, string='Section', compute='_compute_category', store=True, index=True)
    user_can_write = fields.Boolean(compute='_compute_user_can_write')

    # per user
    favorite_ids = fields.One2many('om.knowledge.favorite', 'article_id', string='Favorited by')
    is_favorite = fields.Boolean(
        string='Favorite', compute='_compute_is_favorite', search='_search_is_favorite')
    breadcrumb = fields.Json(compute='_compute_breadcrumb')
    # records
    record_link_ids = fields.One2many('om.knowledge.article.link', 'article_id', string='Linked Records')
    linked_records = fields.Json('Linked Records Summary', compute='_compute_linked_records')

    @api.model
    def _get_versioned_fields(self):
        return ['body']

    # ------------------------------------------------------------------
    # computes
    # ------------------------------------------------------------------

    @api.depends('name', 'eff_internal_permission', 'eff_read_user_ids', 'eff_write_user_ids')
    @api.depends_context('uid')
    def _compute_display_name(self):
        hidden = self.browse()
        if self.env.su and self.env.uid != SUPERUSER_ID:
            # the name of a related record is read with superuser rights: a user who reads a sub-article
            # may not see the title of the parent article that is closed to them
            articles = self.browse(self.ids).exists()
            hidden = articles - articles.sudo(False)._filtered_access('read')
        hidden_ids = set(hidden.ids)
        for article in self:
            if article.id in hidden_ids:
                article.display_name = self.env._('Restricted article')
            else:
                article.display_name = article.name or self.env._('Untitled')

    @api.depends('parent_id', 'parent_id.root_id')
    def _compute_root_id(self):
        for article in self:
            article.root_id = article.parent_id.root_id or article.parent_id or article

    @api.depends(
        'parent_id', 'inherit_access', 'internal_permission', 'member_ids.user_id', 'member_ids.permission',
        'parent_id.eff_internal_permission', 'parent_id.eff_read_user_ids', 'parent_id.eff_write_user_ids')
    def _compute_eff_access(self):
        for article in self:
            members = article.member_ids
            write_users = members.filtered(lambda m: m.permission == 'write').user_id
            read_users = members.filtered(lambda m: m.permission == 'read').user_id
            parent = article.parent_id
            if parent and article.inherit_access:
                internal = parent.eff_internal_permission
                write_users |= parent.eff_write_user_ids
                read_users |= parent.eff_read_user_ids
            else:
                internal = article.internal_permission
            article.eff_internal_permission = internal
            article.eff_write_user_ids = write_users
            article.eff_read_user_ids = read_users - write_users

    @api.depends('eff_internal_permission', 'eff_read_user_ids', 'eff_write_user_ids')
    def _compute_category(self):
        for article in self:
            if article.eff_internal_permission != 'none':
                article.category = 'workspace'
            elif len(article.eff_read_user_ids | article.eff_write_user_ids) > 1:
                article.category = 'shared'
            else:
                article.category = 'private'

    @api.depends_context('uid')
    def _compute_user_can_write(self):
        for article in self:
            article.user_can_write = not article.id or article.has_access('write')

    @api.depends_context('uid')
    @api.depends('favorite_ids.user_id')
    def _compute_is_favorite(self):
        favorites = self.env['om.knowledge.favorite'].search(
            [('user_id', '=', self.env.uid), ('article_id', 'in', self.ids)])
        favorite_articles = set(favorites.article_id.ids)
        for article in self:
            article.is_favorite = article.id in favorite_articles

    @api.model
    def _search_is_favorite(self, operator, value):
        if operator != 'in':
            return NotImplemented
        return [('favorite_ids', 'any', [('user_id', '=', self.env.uid)])]

    @api.depends_context('uid')
    @api.depends('parent_path', 'parent_id.name', 'parent_id.icon')
    def _compute_breadcrumb(self):
        for article in self:
            ancestor_ids = [int(x) for x in (article.parent_path or '').split('/')[:-2] if x]
            ancestors = self.browse(ancestor_ids)._filtered_access('read')
            by_id = {a.id: a for a in ancestors}
            article.breadcrumb = [
                {'id': a.id, 'name': a.display_name, 'icon': a.icon or ''}
                for a in (by_id[i] for i in ancestor_ids if i in by_id)
            ]

    @api.depends('record_link_ids')
    def _compute_linked_records(self):
        for article in self:
            records = []
            for link in article.record_link_ids:
                record = link._get_record()
                if record:
                    records.append({
                        'link_id': link.id, 'res_model': link.res_model, 'res_id': link.res_id,
                        'name': record.display_name,
                        'model_name': self.env['ir.model']._get(link.res_model).name,
                    })
            article.linked_records = records

    # ------------------------------------------------------------------
    # constraints
    # ------------------------------------------------------------------

    @api.constrains('internal_permission', 'inherit_access', 'parent_id', 'member_ids')
    def _check_has_editor(self):
        for article in self:
            if article.eff_internal_permission != 'write' and not article.eff_write_user_ids:
                raise ValidationError(self.env._(
                    'The article "%(name)s" needs at least one person who can edit it: let everyone in the '
                    'company edit it, or add a member who can edit.', name=article.display_name))

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        default_parent_id = self.default_get(['parent_id']).get('parent_id')
        for vals in vals_list:
            parent_id = vals.get('parent_id', default_parent_id)
            if parent_id:
                self.browse(parent_id).check_access('write')
                if 'sequence' not in vals:
                    vals['sequence'] = self._next_sequence(parent_id)
        articles = super(OmKnowledgeArticle, self._with_own_members()).create(vals_list)
        return articles.with_env(self.env)

    def _with_own_members(self):
        """The members given with an article are allowed by the access rights on the article itself."""
        return self.with_context(om_knowledge_members=MEMBERS_OF_ARTICLE)

    def write(self, vals):
        if 'body_revision' in vals:
            vals = dict(vals)
            known_revision = vals.pop('body_revision')
            or_mine = vals.pop('body_revision_or_mine', False)
            if 'body' in vals:
                self._check_body_revision(known_revision, or_mine)
        if vals.get('parent_id'):
            self.browse(vals['parent_id']).check_access('write')
        if 'member_ids' in vals:
            self.check_access('write')
            return super(OmKnowledgeArticle, self._with_own_members()).write(vals)
        return super().write(vals)

    def _check_body_revision(self, known_revision, or_mine=False):
        """Refuse to replace a text that somebody saved after the user opened the article. With ``or_mine``, the
        newer versions of the user, saved without connection and sent later, are known too."""
        for article in self:
            revisions = (article.html_field_history or {}).get('body')
            if revisions and revisions[0]['revision_id'] != known_revision and not (or_mine and all(
                    revision['create_uid'] == self.env.uid
                    for revision in revisions if revision['revision_id'] > known_revision)):
                error = UserError(self.env._(
                    '%(user)s saved another version of the text of this article while you were editing it.\n\n'
                    'Save your version: the other one stays in the version history.\n'
                    'Take the other version: your unsaved changes are lost.',
                    user=revisions[0]['create_user_name']))
                error.context = {'om_knowledge_conflict': True}
                raise error

    def _notify_get_recipients(self, message, **kwargs):
        """An employee who may not read the article anymore gets no more of its messages as a follower; the people
        mentioned in a message, and the followers from outside the company, still do."""
        recipients = super()._notify_get_recipients(message, **kwargs)
        if not self:
            return recipients
        mentioned = set((message.sudo().partner_ids | message.sudo().partner_cc_ids).ids)
        return [
            recipient for recipient in recipients
            if recipient['id'] in mentioned
            or recipient.get('share') or not recipient.get('uid')
            or self.with_user(recipient['uid']).has_access('read')
        ]

    def copy_data(self, default=None):
        vals_list = super().copy_data(default=default)
        if not (default or {}).get('name'):
            for article, vals in zip(self, vals_list, strict=True):
                vals['name'] = self.env._('%s (copy)', article.display_name)
        return vals_list

    @api.model
    def _next_sequence(self, parent_id):
        last = self.sudo().search([('parent_id', '=', parent_id or False)], order='sequence desc', limit=1)
        return (last.sequence or 0) + 1

    # ------------------------------------------------------------------
    # access helpers
    # ------------------------------------------------------------------

    def _access_vals_for_section(self, section):
        """The values that make the article stand on its own at the top of a section, keeping the people who
        reach it now (the current user among the editors)."""
        self.ensure_one()
        user = self.env.user
        if section == 'private':
            return {
                'inherit_access': False,
                'internal_permission': 'none',
                'member_ids': [Command.clear(), Command.create({'user_id': user.id, 'permission': 'write'})],
            }
        internal = self.eff_internal_permission
        if section == 'workspace' and internal == 'none':
            internal = 'write'
        elif section == 'shared':
            internal = 'none'
        writers = self.eff_write_user_ids
        if internal != 'write':
            writers |= user
        readers = self.eff_read_user_ids - writers
        members = [Command.clear()]
        members += [Command.create({'user_id': u.id, 'permission': 'write'}) for u in writers]
        members += [Command.create({'user_id': u.id, 'permission': 'read'}) for u in readers]
        return {'inherit_access': False, 'internal_permission': internal, 'member_ids': members}

    # ------------------------------------------------------------------
    # tree
    # ------------------------------------------------------------------

    @api.model
    def get_tree(self):
        """The articles of the left panel: all the active articles the user reads."""
        articles = self.search([('active', '=', True)])
        writable = set(articles._filtered_access('write').ids)
        favorites = self.env['om.knowledge.favorite'].search(
            [('user_id', '=', self.env.uid), ('article_id', 'in', articles.ids)])
        return {
            'articles': [{
                'id': article.id,
                'name': article.display_name,
                'icon': article.icon or '',
                'parent_id': article.parent_id.id,
                'category': article.category,
                'can_write': article.id in writable,
            } for article in articles],
            'favorite_ids': favorites.article_id.ids,
            'is_manager': self.env.user.has_group('om_knowledge.group_om_knowledge_manager'),
        }

    @api.model
    def create_article(self, section='workspace', parent_id=False, template_id=False):
        """Create an article from the left panel and return its id."""
        vals = {}
        if template_id:
            template = self.env['om.knowledge.template'].browse(template_id)
            vals.update({'name': template.name, 'icon': template.icon, 'body': template.body})
        if parent_id:
            vals['parent_id'] = parent_id
        else:
            vals['sequence'] = self._next_sequence(False)
            if section in ('private', 'shared'):
                vals.update({
                    'internal_permission': 'none',
                    'member_ids': [Command.create({'user_id': self.env.uid, 'permission': 'write'})],
                })
            else:
                vals['internal_permission'] = 'write'
        return self.create(vals).id

    def move_to(self, parent_id=False, before_id=False, section=False):
        """Move the article under another one (``parent_id``), or at the top of a section, before the article
        ``before_id`` (at the end without it)."""
        self.ensure_one()
        self.check_access('write')
        parent = self.browse(parent_id)
        if parent:
            parent.check_access('write')
            if parent == self or parent.parent_path.startswith(self.parent_path):
                raise UserError(self.env._('An article cannot be placed under itself or one of its sub-articles.'))
            vals = {'parent_id': parent.id, 'inherit_access': True} if parent != self.parent_id else {}
        else:
            section = section or self.category
            vals = {}
            if self.parent_id or section != self.category:
                vals = dict(self._access_vals_for_section(section), parent_id=False)
        if vals:
            self.sudo().write(vals)
        self._resequence(before_id)
        return True

    def _resequence(self, before_id=False):
        self.ensure_one()
        domain = Domain('parent_id', '=', self.parent_id.id) & Domain('id', '!=', self.id)
        if not self.parent_id:
            domain &= Domain('category', '=', self.category)
        siblings = list(self.search(domain, order='sequence, id'))
        before = self.browse(before_id)
        index = siblings.index(before) if before in siblings else len(siblings)
        siblings.insert(index, self)
        for sequence, article in enumerate(siblings, start=1):
            if article.sequence != sequence:
                article.sudo().sequence = sequence

    # ------------------------------------------------------------------
    # actions
    # ------------------------------------------------------------------

    @api.model
    def action_home(self):
        """Open the favorite, or the first article, of the user; create one when they have none."""
        favorite = self.env['om.knowledge.favorite'].search(
            [('user_id', '=', self.env.uid), ('article_id.active', '=', True)], limit=1)
        article = favorite.article_id
        if not article:
            article = (self.search([('parent_id', '=', False), ('category', '=', 'workspace')], limit=1)
                       or self.search([], limit=1))
        if not article:
            article = self.browse(self.create_article('private'))
        return article._get_open_action()

    def _get_open_action(self):
        action = self.env['ir.actions.act_window']._for_xml_id('om_knowledge.action_om_knowledge_article')
        action.update({'res_id': self.id, 'views': [(False, 'form')], 'view_mode': 'form'})
        return action

    def action_open_article(self):
        self.ensure_one()
        return self._get_open_action()

    def action_open_access(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Share "%s"', self.display_name),
            'res_model': self._name,
            'res_id': self.id,
            'views': [(self.env.ref('om_knowledge.om_knowledge_article_view_form_access').id, 'form')],
            'target': 'new',
            'context': {'dialog_size': 'medium'},
        }

    def action_add_cover(self):
        """Give the article one of the bundled covers; the user can upload their own one instead."""
        for article in self:
            number = (article.id or 0) % COVER_COUNT + 1
            with file_open(f'om_knowledge/static/img/cover_{number}.jpg', 'rb') as cover:
                article.cover_image = BinaryBytes(cover.read())
        return True

    def action_toggle_favorite(self):
        self.check_access('read')
        Favorite = self.env['om.knowledge.favorite']
        for article in self:
            favorite = Favorite.search([('user_id', '=', self.env.uid), ('article_id', '=', article.id)])
            if favorite:
                favorite.unlink()
            else:
                Favorite.create({'article_id': article.id})
        return True

    def action_archive(self):
        """Move the articles and their sub-articles to the trash."""
        self.check_access('write')
        descendants = self.sudo().search([('id', 'child_of', self.ids), ('id', 'not in', self.ids)])
        descendants.write({'active': False})
        return super().action_archive()

    def action_unarchive(self):
        """Restore the articles and their sub-articles from the trash. An article whose parent is still in
        the trash goes back at the top of its section."""
        self.check_access('write')
        res = super().action_unarchive()
        for article in self:
            descendants = self.sudo().with_context(active_test=False).search(
                [('id', 'child_of', article.id), ('active', '=', False)])
            descendants.write({'active': True})
            if article.parent_id and not article.parent_id.active:
                category = article.category
                article.sudo().write(dict(article._access_vals_for_section(category), parent_id=False))
                article._resequence()
        return res

    def action_delete_permanently(self):
        self.check_access('unlink')
        self.unlink()
        return {
            'type': 'ir.actions.client',
            'tag': 'soft_reload',
        }

    def action_save_as_template(self):
        self.ensure_one()
        template = self.env['om.knowledge.template'].create({
            'name': self.name or self.env._('Untitled'),
            'icon': self.icon,
            'body': self.body,
        })
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'om.knowledge.template',
            'res_id': template.id,
            'views': [(False, 'form')],
            'target': 'current',
        }

    @api.model
    def get_linkable_models(self):
        """The kinds of records the user can link an article to: the business models they read."""
        models = self.env['ir.model'].sudo().search([('transient', '=', False), ('abstract', '=', False)])
        result = []
        for model in models:
            if model.model not in self.env or model.model.startswith(TECHNICAL_MODEL_PREFIXES):
                continue
            if self.env[model.model].has_access('read'):
                result.append({'model': model.model, 'name': model.name})
        return sorted(result, key=lambda m: m['name'].lower())

    # ------------------------------------------------------------------
    # records
    # ------------------------------------------------------------------

    @api.model
    def get_record_articles(self, res_model, res_id):
        """The articles linked to a record, that the user can read."""
        Link = self.env['om.knowledge.article.link']
        Link._check_record(res_model, res_id)
        links = Link.search([('res_model', '=', res_model), ('res_id', '=', res_id)])
        articles = links.article_id.filtered('active')
        links = links.filtered(lambda link: link.article_id in articles)
        return {
            'articles': [{
                'id': link.article_id.id,
                'link_id': link.id,
                'name': link.article_id.display_name,
                'icon': link.article_id.icon or '',
                'path': ' / '.join(a['name'] for a in link.article_id.breadcrumb or []),
                'can_unlink': link.has_access('unlink'),
            } for link in links.sorted(lambda link: (link.article_id.name or '').lower())],
        }

    @api.model
    def create_article_for_record(self, res_model, res_id):
        """A new workspace article about a record, linked to it."""
        record = self.env['om.knowledge.article.link']._check_record(res_model, res_id)
        article = self.browse(self.create_article('workspace'))
        article.write({'name': record.display_name})
        article.link_record(res_model, res_id)
        return article.id

    def link_record(self, res_model, res_id):
        """Link the articles to a record; the articles already linked to it are left as they are."""
        self.check_access('read')
        Link = self.env['om.knowledge.article.link']
        existing = Link.search([
            ('article_id', 'in', self.ids), ('res_model', '=', res_model), ('res_id', '=', res_id)])
        return Link.create([
            {'article_id': article.id, 'res_model': res_model, 'res_id': res_id}
            for article in self - existing.article_id
        ]).ids

    # ------------------------------------------------------------------
    # comments on the text
    # ------------------------------------------------------------------

    def get_comments(self):
        """The comment threads of the article, with their messages and where their text is."""
        self.ensure_one()
        self.check_access('read')
        text = body_text(self.body)
        can_write = self.has_access('write')
        threads = []
        for comment in self.env['om.knowledge.comment'].search([('article_id', '=', self.id)]):
            anchor = comment._get_anchor(text)
            threads.append({
                'id': comment.id,
                'quote': comment.quote,
                'prefix': comment.prefix or '',
                'suffix': comment.suffix or '',
                'detached': not anchor,
                'is_resolved': comment.is_resolved,
                'resolved_by': comment.resolved_uid.name or '',
                'can_delete': can_write or comment.create_uid == self.env.user,
                'messages': [{
                    'id': message.id,
                    'body': message.body,
                    'author': message.author_id.name or '',
                    'author_id': message.author_id.id,
                    'date': fields.Datetime.to_string(message.create_date),
                    'is_mine': message.author_id == self.env.user,
                } for message in comment.message_ids],
            })
        return threads

    def add_comment(self, quote, prefix, suffix, body):
        """Start a comment thread on a part of the text."""
        self.ensure_one()
        body = (body or '').strip()
        if not body:
            raise UserError(self.env._('Write a message first.'))
        self.env['om.knowledge.comment'].create({
            'article_id': self.id,
            'quote': quote,
            'prefix': (prefix or '')[-CONTEXT_SIZE:],
            'suffix': (suffix or '')[:CONTEXT_SIZE],
            'message_ids': [Command.create({'body': body})],
        })
        return self.get_comments()

    @api.model
    def get_embedded_view_info(self, res_model):
        """Whether the user may read the records of an embedded view, and the name of their kind."""
        if (res_model not in self.env or res_model.startswith(TECHNICAL_MODEL_PREFIXES)
                or self.env[res_model]._abstract or self.env[res_model]._transient
                or not self.env[res_model].has_access('read')):
            return {'allowed': False, 'name': ''}
        return {'allowed': True, 'name': self.env['ir.model']._get(res_model).name}

    # ------------------------------------------------------------------
    # search
    # ------------------------------------------------------------------

    @api.model
    def search_articles(self, term, limit=30):
        """Full-text search on the title and the body: the articles with all the words of ``term``, with a
        snippet of their text."""
        return [{
            'id': article.id,
            'name': article.display_name,
            'icon': article.icon or '',
            'snippet': snippet,
            'path': ' / '.join(a['name'] for a in article.breadcrumb or []),
        } for article, snippet in self._search_with_snippets(term, limit=limit)]

    @api.model
    def _search_with_snippets(self, term, domain=None, limit=30):
        """Return ``(article, snippet)`` pairs of the articles within ``domain`` whose title or text has all
        the words of ``term``."""
        words = (term or '').lower().split()
        if not words:
            return []
        domain = Domain.AND([
            Domain(domain or Domain.TRUE),
            *(Domain('name', 'ilike', word) | Domain('body', 'ilike', html_escape(word, quote=False))
              for word in words),
        ])
        phrase = ' '.join(words)
        results = []
        for article in self.search(domain, limit=limit * 3):
            text = re.sub(r'\s+', ' ', html_to_inner_content(article.body or '')).strip()
            lowered = text.lower()
            haystack = f"{(article.name or '').lower()} {lowered}"
            # the words were found in the html: keep the articles that have them in their text
            if not all(word in haystack for word in words):
                continue
            position = lowered.find(phrase)
            if position < 0:
                position = min((lowered.find(word) for word in words if word in lowered), default=-1)
            start = max(position - SNIPPET_SIZE // 3, 0) if position > 0 else 0
            results.append((article, ('...' if start else '') + text[start:start + SNIPPET_SIZE]))
            if len(results) >= limit:
                break
        return results
