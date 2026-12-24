from werkzeug.exceptions import NotFound

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class OmScreenMediaMixin(models.AbstractModel):
    """ The media settings of a public screen, which also has a time zone (``tz``). """
    _name = 'om.screen.media.mixin'
    _description = "Screen Media Settings"

    media_layout = fields.Selection(
        [('none', "Numbers only"), ('side', "Media beside the numbers"), ('full', "Media on the full screen")],
        string="Layout", default='none', required=True,
        help="Numbers only: no media. Beside the numbers: both are always there. Full screen: the media fill the "
             "screen with a small line of numbers, and the numbers come back at each call.")
    media_position = fields.Selection(
        [('left', "Left"), ('right', "Right")], default='left', required=True,
        help="Where the media are. On an upright screen: left is above, right is below.")
    media_share = fields.Selection(
        [('40', "40%"), ('50', "50%"), ('60', "60%"), ('70', "70%")], string="Media Size", default='60', required=True,
        help="The part of the screen for the media; the numbers get the rest.")
    media_fit = fields.Selection(
        [('contain', "Show it whole"), ('cover', "Fill the space")], string="Fit", default='contain', required=True,
        help="Show it whole: there can be bars around it. Fill the space: the edges can be cut. YouTube videos are "
             "always shown whole.")
    media_sound = fields.Boolean(
        string="Sound of the Videos",
        help="It goes down during a call. The browser asks for one click on the screen before it plays any sound.")
    media_return = fields.Integer(
        string="Numbers After a Call (Seconds)", default=15,
        help="How long the numbers stay on the full screen after a call.")

    @api.constrains('media_return')
    def _check_media_return(self):
        if any(not 3 <= screen.media_return <= 600 for screen in self):
            raise ValidationError(self.env._("The numbers stay between 3 and 600 seconds after a call."))

    def _media_shown(self, items):
        """ The media of today, in the time zone of the screen. """
        self.ensure_one()
        if self.media_layout == 'none':
            return items.browse()
        return items._filter_shown(fields.Date.context_today(self.with_context(tz=self.tz)))

    def _media_response(self, items, media_id, versioned=False):
        """ The file of an image or a video of this screen, for its public route.

        :param versioned: the address has the version of the file, so the browser can keep it
        """
        item = self._media_shown(items).filtered(
            lambda item: item.id == media_id and item.media_type in ('image', 'video'))
        if not item:
            raise NotFound()
        return item._get_file_stream().get_response(as_attachment=False, immutable=versioned)

    def _media_values(self, items, base_url):
        """ The settings and the media of today, for the player. """
        shown = self._media_shown(items)
        return {
            'layout': self.media_layout if shown else 'none',
            'position': self.media_position,
            'share': self.media_share,
            'fit': self.media_fit,
            'sound': self.media_sound,
            'return_seconds': self.media_return,
            'items': [item._player_values(base_url) for item in shown],
        }
