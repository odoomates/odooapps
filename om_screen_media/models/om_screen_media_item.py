import os
import re

from odoo import api, fields, models
from odoo.exceptions import ValidationError

# played by the browsers of the usual TVs, sticks and tablets
VIDEO_TYPES = {'.mp4': 'video/mp4', '.m4v': 'video/mp4', '.webm': 'video/webm'}
MAX_VIDEO_MB = 60
YOUTUBE = re.compile(
    r'^(?:https?://)?(?:www\.|m\.)?(?:youtu\.be/|youtube(?:-nocookie)?\.com/'
    r'(?:watch\?(?:[^#]*&)?v=|embed/|shorts/|live/))([\w-]{11})(?![\w-])', re.IGNORECASE)


class OmScreenMediaItem(models.AbstractModel):
    """ An image or a video of a public screen. A module inherits it with a link to its own screen. """
    _name = 'om.screen.media.item'
    _description = "Screen Media"
    _order = 'sequence, id'

    name = fields.Char(required=True)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    media_type = fields.Selection(
        [('image', "Image"), ('video', "Video"), ('youtube', "YouTube")],
        string="Type", default='image', required=True)
    image = fields.Image(max_width=1920, max_height=1920)
    video = fields.Binary(attachment=True)
    video_filename = fields.Char()
    youtube_url = fields.Char(string="YouTube Link")
    youtube_id = fields.Char(compute='_compute_youtube_id', store=True)
    seconds = fields.Integer(default=10, help="How long the image stays on the screen.")
    stop_after = fields.Integer(
        string="Stop After (Seconds)", help="Go to the next one after this time. 0: play the video to its end.")
    date_from = fields.Date(string="From", help="First day on the screen. Empty: from now on.")
    date_to = fields.Date(string="Until", help="Last day on the screen. Empty: no end.")

    @api.depends('youtube_url')
    def _compute_youtube_id(self):
        for item in self:
            match = YOUTUBE.match((item.youtube_url or '').strip())
            item.youtube_id = match and match[1]

    @api.constrains('media_type', 'image', 'video', 'video_filename', 'youtube_url')
    def _check_content(self):
        for item in self:
            if item.media_type == 'image' and not item.image:
                raise ValidationError(self.env._("Add the image of %s.", item.name))
            if item.media_type == 'youtube' and not item.youtube_id:
                raise ValidationError(self.env._("The YouTube link of %s is not the link of a video.", item.name))
            if item.media_type == 'video':
                item._check_video()

    def _check_video(self):
        if not self.video:
            raise ValidationError(self.env._("Add the video of %s.", self.name))
        if not self._video_mimetype():
            raise ValidationError(self.env._("%s: use an MP4 or WebM video, screens may not play others.", self.name))
        if self.video.size > MAX_VIDEO_MB * 1024 * 1024:
            raise ValidationError(self.env._(
                "The video of %(name)s is larger than %(limit)s MB: make it smaller, or use YouTube.",
                name=self.name, limit=MAX_VIDEO_MB))

    @api.constrains('seconds', 'stop_after', 'date_from', 'date_to')
    def _check_times(self):
        for item in self:
            if item.seconds < 1 or item.stop_after < 0:
                raise ValidationError(self.env._("An image stays at least one second, a time cannot be negative."))
            if item.date_from and item.date_to and item.date_from > item.date_to:
                raise ValidationError(self.env._("The last day of %s is before its first day.", item.name))

    def _video_mimetype(self):
        return VIDEO_TYPES.get(os.path.splitext(self.video_filename or '')[1].lower())

    def _filter_shown(self, today):
        """ The media of this day, in their order. """
        return self.filtered(lambda item: item.active
                             and (not item.date_from or item.date_from <= today)
                             and (not item.date_to or item.date_to >= today)).sorted()

    def _player_values(self, base_url):
        """ What the player needs. ``base_url`` is the public route of the screen that gives the files. """
        self.ensure_one()
        # a new version has a new address: the browser keeps the files, and still shows a changed one
        version = int(self.write_date.timestamp())
        values = {
            'key': f"{self.id}-{version}",
            'type': self.media_type,
            'limit': self.seconds if self.media_type == 'image' else self.stop_after,
        }
        if self.media_type == 'youtube':
            values['youtube_id'] = self.youtube_id
        else:
            values['url'] = f"{base_url}/{self.id}?v={version}"
        return values

    def _get_file_stream(self):
        """ The file for the public route; the video can be read in parts, as the browsers ask. """
        self.ensure_one()
        Binary = self.env['ir.binary'].sudo()
        if self.media_type == 'video':
            return Binary._get_stream_from(self.sudo(), 'video', mimetype=self._video_mimetype())
        return Binary._get_image_stream_from(self.sudo(), 'image')
