# A product and its variants show the same fields: a rule on a field of one applies to the other.
PRODUCT_MODELS = ('product.template', 'product.product')
# the same value under two names
PRODUCT_ALIASES = (
    ('list_price', 'lst_price'),
    *((f'image_{size}', f'image_variant_{size}') for size in (1920, 1024, 512, 256, 128)),
)


def product_twins(env, model_name, field_name):
    """ The other ``(model, field)`` of products and variants holding the value of this field. """
    if model_name not in PRODUCT_MODELS or PRODUCT_MODELS[0] not in env:
        return []
    names = next((aliases for aliases in PRODUCT_ALIASES if field_name in aliases), (field_name,))
    return [
        (model, name)
        for model in PRODUCT_MODELS for name in names
        if name in env[model]._fields and (model, name) != (model_name, field_name)
    ]


def reads_only_shared(env, names, model_name, twin_name):
    """ Whether the fields of ``model_name`` among ``names`` all exist on ``twin_name`` too. """
    return all(name in env[twin_name]._fields for name in names if name in env[model_name]._fields)
