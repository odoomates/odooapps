Odoo Mates Pen - No Code Customizer
===================================

A no code customizer and Studio for Odoo Community: app builder, form and
view editor, custom fields and report designer: codeless customization, all by drag and drop.

* Edit forms, lists, kanban, search, calendar, pivot, graph and activity views by
  clicking and dragging on the real screen
* Add custom fields of any kind, tabs, columns, smart buttons, header buttons, ribbons,
  a chatter and stages
* No code app builder: new apps with their menus and icon, and edit the menus of any app
* Report designer: PDF reports from blocks, or add blocks to the reports of modules
* Approvals on buttons, automations and access rights
* Drafts, undo and redo, published versions, translations and a health check
* Export everything as an installable module, and import it back

Approvals on buttons
====================
In Pen Studio, *Approvals* says which button of a form needs an approval, by whom (a group or a person) and
for which records. A click on the button then shows who has to approve, with the buttons to approve, reject or
ask for it.

What an approval is worth:

* It is given for the record as it is: once the record or its lines change, a new one is needed. A message,
  an activity, a follower or an attachment in the chatter changes nothing.
* It counts for one run. When the button only opens a window and nothing changed yet, the approval stays.
* It is valid for the days set on the rule, 7 by default.
* The person who approved does not run the button on that approval, and the person who asked for it does not
  give it: a second approver, or someone else running the button, is needed. When a single person does both,
  tick *Approvers can approve their own requests* on the rule.
* When several records are started together, all of them need their approval, or none runs.
* A new or changed rule applies at once.
* Approvals given before these rules were in place stay in the history, and have to be given again.

What waits for the approval: the button, wherever a person starts it. That is the form, the selected
records of a list, any other call of the web client, and the external API (XML-RPC, JSON-RPC and JSON-2). A
server action waits when a rule is on its button, and when its code calls the button of a rule on the
records it is started on, such as the *Confirm* entry of the Actions menu.

What does not wait:

* Scheduled actions, automation rules and the code of an app that uses the same method as part of its work,
  including the wizards and the other buttons that lead to the same result: put a rule on each button that
  matters.
* Writing the fields of a record, by hand or with an import: use the access rights for that. An import cannot
  press a button, and what it changes needs a new approval.
* Buttons that open a screen or print a report: there is nothing to run.

Depends
=======
[web] addon Odoo

Tech
====
* [Python] - Models
* [XML] - Odoo views
* [JavaScript] - OWL components

Installation
============
- www.odoo.com/documentation/19.0/setup/install.html
- Install our custom addon

Authors
-------
* Developer: Odoo Mates , odoomates@gmail.com
