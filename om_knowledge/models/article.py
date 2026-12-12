import re

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command, Domain
from odoo.tools import BinaryBytes, file_open
from odoo.tools.mail import html_to_inner_content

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
                            'mail.', 'discuss.', 'om.knowledge.favorite', 'om.knowledge.article.member')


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
    member_ids = fields.One2many('om.knowledge.article.member', 'article_id', string='Members', copy=True)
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

    @api.model
    def _get_versioned_fields(self):
        return ['body']

    # ------------------------------------------------------------------
    # computes
    # ------------------------------------------------------------------

    @api.depends('name')
    def _compute_display_name(self):
        for article in self:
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
        for vals in vals_list:
            if vals.get('parent_id'):
                self.browse(vals['parent_id']).check_access('write')
                if 'sequence' not in vals:
                    vals['sequence'] = self._next_sequence(vals['parent_id'])
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('parent_id'):
            self.browse(vals['parent_id']).check_access('write')
        return super().write(vals)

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
    # search
    # ------------------------------------------------------------------

    @api.model
    def search_articles(self, term, limit=30):
        """Full-text search on the title and the body: the articles with all the words of ``term``, with a
        snippet of their text."""
        words = (term or '').lower().split()
        if not words:
            return []
        domain = Domain.AND(Domain('name', 'ilike', word) | Domain('body', 'ilike', word) for word in words)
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
            snippet = ('...' if start else '') + text[start:start + SNIPPET_SIZE]
            results.append({
                'id': article.id,
                'name': article.display_name,
                'icon': article.icon or '',
                'snippet': snippet,
                'path': ' / '.join(a['name'] for a in article.breadcrumb),
            })
            if len(results) >= limit:
                break
        return results
