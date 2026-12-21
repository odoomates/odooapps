==========================================
Foodics Connector - Loyalty and Gift Cards
==========================================

Bridge between the Foodics Connector (``om_foodics``) and the loyalty programs
of the Odoo point of sale (``pos_loyalty``), installed with them:

* the loyalty points of each customer become an Odoo loyalty card, in a loyalty
  program made from the Foodics loyalty settings (points per currency unit or
  per order, minimum order, reward and points needed);
* the unused, not expired loyalty rewards become coupons with their Foodics
  code, customer and last day, in a coupon program per kind of reward; a reward
  used in Foodics since its import has no point left, a coupon used in Odoo
  stays used;
* the gift cards become Odoo gift cards with their code and balance: the cards
  used at least once (Foodics lists their transactions, not the cards) and the
  cards sold with the imported orders;
* a card takes its Foodics balance once, when it is made; after that each
  import adds the Foodics loyalty and gift card transactions, each one once,
  with a line in the history of the card: what the card earned or spent in
  the Odoo point of sale stays;
* when a balance does not match Foodics (with what was done in Odoo), the card
  is not changed: the mismatch report of the connector notes it. The managers
  can reset every balance from Foodics with a button on the account;
* without access to the Foodics transactions, the cards never used in Odoo take
  the Foodics balance; the others are noted in the mismatch report;
* no e-mail is sent to the customers;
* Switch to Odoo: the people step also imports the loyalty and gift cards.

The programs are made once, for the points of sale of the Foodics branches;
change them in Odoo as needed. The Foodics IDs stay in the links of the app:
the programs and cards remain when the app is uninstalled.

Credits
=======

Odoo Mates, odoomates@gmail.com
