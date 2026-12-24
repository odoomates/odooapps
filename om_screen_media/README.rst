===================
Screen Media Player
===================

Images, videos and YouTube on the public screens of Odoo Mates. A base module, installed with the queue display
(``om_queue``) and the order board of the Point of Sale (``om_pos_order_board``).

Features
========

* Images, MP4 and WebM videos (up to 60 MB) and YouTube links in one list, with an order, seconds and dates.
* Layouts: beside the numbers (left or right, 40% to 70% of the screen), or on the full screen until a number is called.
* The sound of a video goes down during a call. Browsers play sound only after one click on the page.
* A video that does not play is skipped. When nothing plays, the screen shows its numbers only and tries again later.
* The files are given only to the screens with the secret link, and only on their days.

YouTube needs the internet, can show advertisements and has its own terms for public places: an uploaded video is the
safer choice.

For developers
==============

* ``om.screen.media.item``: abstract model of an image or video. Inherit it with a link to your screen.
* ``om.screen.media.mixin``: the settings of a screen, with ``_media_values`` and ``_media_response`` for its routes.
* ``@om_screen_media/public_screen``: the page of a public screen, with the calls, the clock and the media.

Credits
=======

Odoo Mates, odoomates@gmail.com
