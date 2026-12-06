# The cheques used to print 16 px (4.2 mm) right of the positions set on their format, the side padding of the
# report page. Now that the positions are measured from the edge of the page, existing formats move right by the
# same amount so that the cheques already calibrated on them still print at the same place.
PADDING_MM = 4.2


def migrate(cr, version):
    if not version:
        return
    cr.execute(
        "UPDATE account_check_format SET offset_x = COALESCE(offset_x, 0) + %s",
        [PADDING_MM],
    )
