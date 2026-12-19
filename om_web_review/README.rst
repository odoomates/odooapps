===========
Review View
===========

A new "review" view type: the records of the current search shown one at a time, full screen, with big
action buttons and keyboard shortcuts, to work through a pile fast (bills to post, leads to qualify,
requests to approve).

Use
===

Open a list (for instance Vendor Bills), choose the Review view in the view switcher. The pile is the
records of the search, in its order, without those already done.

* Right arrow or J: next record (skip), left arrow or K: previous record
* E: open the full form, the breadcrumb brings you back to the same place
* Z: undo the last skip, ?: the list of shortcuts
* The keys shown on the buttons run them, like a click: confirmations and wizards open as usual and
  the review goes on once they close
* A record that no longer matches the search, or is done, leaves the pile; "Done" and "Skipped"
  count them, the end shows a summary with "Review skipped" and "Back to list"
* With ``attachment="1"`` the scan of the record (its main attachment, else its newest PDF or image)
  is shown beside the fields
* On a phone: swipe left to skip, right to go back, the buttons stay at the bottom

The buttons run with the rights of the user. Who cannot write the records gets the buttons changing
them disabled, and the fields read only.

At most 2000 records are taken from a search at a time.

For developers
==============

::

    <review title="partner_id" subtitle="ref" attachment="1" done_domain="[('state', '!=', 'draft')]">
        <field name="invoice_date" editable="1"/>
        <field name="amount_total"/>
        <button name="action_post" type="object" string="Post" hotkey="a" class="btn-primary"/>
        <button name="button_cancel" type="object" string="Cancel" hotkey="x" confirm="Cancel this bill?"/>
    </review>

* ``title``, ``subtitle``: fields shown large at the top (the record name when no title is given)
* ``done_domain``: records already reviewed, left out of the pile
* ``<field>``: read only, unless ``editable="1"``; one2many fields cannot be shown
* ``<button>``: of type object or action, ``hotkey`` one letter or digit, not J, K, E, Z, and given
  once; ``access="read"`` keeps a button enabled for users who only read the records (when the
  method checks the rights itself)

Add ``review`` to the views of an action with an ``ir.actions.act_window.view`` record, after the
list, so that it does not become the first view.

Bridges, installed automatically with their app: ``om_web_review_account`` (draft vendor bills),
``om_web_review_crm`` (lead triage), ``om_web_review_approval`` (requests waiting for you).
