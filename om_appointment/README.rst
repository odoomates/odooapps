============
Appointments
============

Customers book a time with a person or a room on a public page. The booking
is a meeting in the calendar, so reminders, video calls and the calendar
synchronizations work as for any other meeting.

Features
========

* Appointment types with a duration, a place (online, at an address, by
  phone), texts, questions for the customer, and a page with its own address.
* People: the customer chooses, or the appointment is given to the least busy.
* Rooms, tables, chairs: with a capacity, and several bookings at the same
  time when they can be shared.
* Availability from weekly opening hours, from the working schedule of each
  person, or both; days off and public holidays; free time before and after;
  minimum notice, days ahead, start every N minutes, most bookings per day.
* A meeting shown as busy in the calendar takes the time. Two visitors who
  send the form for the last free time at the same moment: one gets it, the
  other is asked to choose another time.
* Online and phone appointments are shown in the time zone of the visitor,
  appointments at an address in the time zone of the place.
* Confirmation, change, cancellation and reminder emails, with a calendar
  file. The link in the email lets the customer move or cancel until some
  hours before.
* Confirm by hand: requests hold the time until somebody confirms them.
* The meeting moved, given to a colleague or deleted in the calendar: the
  booking follows, and the customer gets an email.
* Bookings as list, calendar, kanban by status, pivot and graph.
* Code to embed the page in any website, and the customer's bookings in the
  portal (``/my/appointments``).

Configuration
=============

* Give the Appointments User or Manager right to the users. A user sees their
  own bookings and those of the resources; a manager sees everything and
  sets up the types.
* Appointments > New: name, people or resources, opening hours. Then *Open
  for Booking*, and share the link.
* Appointments > Configuration > Resources: rooms, tables and their days off.
* Appointments > Configuration > Settings: how many bookings one network
  address can send in an hour, and one email address can have to come.
* The booking form uses the captcha set in the general settings, if there is
  one.

Good to know
============

* A type that is not in the list of appointments still opens with its link:
  the link is not a secret.
* A booking entered by the team can be at a time that is already taken: the
  form shows a warning.
* The team marks bookings as done or no-show; nothing does it by itself.

Credits
=======

Odoo Mates, odoomates@gmail.com
