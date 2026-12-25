def _card_payload(overrides=None):
    base = {
        "title": "Test Card",
        "collection closed": False,
    }
    if overrides:
        base.update(overrides)
    return base
