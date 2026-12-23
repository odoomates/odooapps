==================================
Queue Management and Token Display
==================================

Tokens for waiting rooms: clinics, banks, service desks, pharmacies and pickup counters.

* **Queues, services and counters**: each service has its own numbers (A-001, B-001...), restarted every day in the
  time zone of the queue, a priority, a colour and the minutes a token takes.
* **Reception**: one tap on a service issues the next number, with an optional customer, phone, note and priority
  flag, and opens an 80 mm ticket for the receipt printer.
* **Counter screen**: Call Next (priority tokens first, then high priority services, then first come first served),
  Recall, Start, Done, No-Show and Transfer to another service or counter, with keyboard shortcuts
  (N, R, S, D, X, T) and the live list of the waiting tokens. It also fits a phone.
* **Display**: a public link with a secret key for the TV of the waiting room, no login. Now serving with the
  counters, the last calls, the people waiting per service, a clock and a scrolling message. A new call flashes,
  chimes and is read aloud by the voice of the browser, in the language of the queue. Live through the Odoo bus,
  with a regular check as a fallback. The display shows numbers and counter names only, never a name.
* **Images and videos** (optional): images, uploaded MP4 or WebM videos and YouTube on the display, beside the
  numbers or on the full screen between two calls, with their order and dates. The sound of a video goes down during
  a call. The browser asks for one click on the page before it plays any sound.
* **Analysis**: tokens per day, average waiting and service minutes per service and counter.
* **Rights**: Queue User (reception and counters) and Queue Manager (configuration and analysis).

For developers
==============

Other modules issue tokens with ``self.env['om.queue'].issue_token(service, partner=None, origin=None)``.
``om.queue.token._on_call()`` is called on every call and recall: override it to tell the customer, by text message
for example.

Usage
=====

#. Queue > Configuration > Queues: add the services and the counters.
#. In the Display tab, copy the link and open it in the browser of the TV; click once on the page for the sound.
#. In the Media tab, choose a layout and add images and videos.
#. Reception issues the tokens, each counter calls them from Queue > Counter.

Credits
=======

Odoo Mates
