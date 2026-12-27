def with_new_values(records, vals_list, new_values):
    """ The values of new `records`, for the fields only the signing changes: `new_values`, whatever the defaults of
    the user, except those given by the code (the super user).

    :return: (the values, whether a user gave other ones by hand) """
    by_hand = not records.env.su and any(
        (vals[name] or False) != value
        for vals in vals_list for name, value in new_values.items() if name in vals)
    return [{**new_values, **vals} for vals in vals_list], by_hand
