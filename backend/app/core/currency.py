"""Indian rupee presentation for the marketplace and negotiation agents."""

# Accept Indian and international grouping on input. Always emit Indian grouping.
AMOUNT_PATTERN = r"(?:\d{1,2}(?:,\d{2})*,\d{3}|\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?"


def format_inr(value: float) -> str:
    """Group the last three digits together and higher digits in pairs."""
    whole, paise = f"{abs(value):.2f}".split(".")
    prefix, grouped = whole[:-3], whole[-3:]
    while prefix:
        grouped = prefix[-2:] + "," + grouped
        prefix = prefix[:-2]
    sign = "-" if value < 0 else ""
    return f"{sign}₹{grouped}.{paise}"
