=========================
Foodics Connector - Staff
=========================

Bridge between the Foodics Connector (``om_foodics``) and the employee login of
the Odoo point of sale (``pos_hr``), installed with them:

* the Foodics users become employees: linked to the employee of the same work
  e-mail or Foodics user number, else created with their name, e-mail and
  phone. The Foodics user number is shown on the employee form (HR managers).
  The badge ID and the PIN are never written nor matched: they stay the point
  of sale login of the employee, set in Odoo;
* each employee may log in to the points of sale of the branches given in
  Foodics, the owner of the business as a manager of every point of sale. The
  access is only added, never removed;
* the points of sale made for the branches use the employee login;
* the imported orders keep their cashier (who closed the order, else who
  opened it), and a session per Foodics till its cashier;
* Switch to Odoo: the people step also imports the staff.

The Foodics IDs stay in the links of the app: the employees remain when the app
is uninstalled (only their Foodics user number goes with it).

Credits
=======

Odoo Mates, odoomates@gmail.com
