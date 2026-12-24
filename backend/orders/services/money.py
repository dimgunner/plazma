def format_amount(kopecks):
    if kopecks is None:
        return "-"
    value = int(kopecks)
    sign = "-" if value < 0 else ""
    value = abs(value)
    rubles, cents = divmod(value, 100)
    grouped = f"{rubles:,}".replace(",", " ")
    return f"{sign}{grouped},{cents:02d}"


def format_kopecks(kopecks):
    if kopecks is None:
        return "-"
    return f"{format_amount(kopecks)} руб."


def line_total(unit_price_kopecks, quantity):
    if unit_price_kopecks is None:
        return None
    return int(unit_price_kopecks) * int(quantity)
