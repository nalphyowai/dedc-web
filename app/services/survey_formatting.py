"""Shared display formatting for the public survey pages."""

MYANMAR_DIGITS = str.maketrans("0123456789", "၀၁၂၃၄၅၆၇၈၉")

MYANMAR_MONTHS = {
    1: "ဇန်နဝါရီ",
    2: "ဖေဖော်ဝါရီ",
    3: "မတ်",
    4: "ဧပြီ",
    5: "မေ",
    6: "ဇွန်",
    7: "ဇူလိုင်",
    8: "သြဂုတ်",
    9: "စက်တင်ဘာ",
    10: "အောက်တိုဘာ",
    11: "နိုဝင်ဘာ",
    12: "ဒီဇင်ဘာ",
}


def to_myanmar_number(value):
    return str(value).translate(MYANMAR_DIGITS)


def _year_month_text(value, with_year_word):
    """Format one date as a Burmese year and month phrase."""
    year_text = to_myanmar_number(value.year) if value else ""
    month_text = MYANMAR_MONTHS.get(value.month, "") if value else ""
    if year_text and month_text:
        if with_year_word:
            return f"{year_text} ခုနှစ် {month_text}လ"
        return f"{year_text} {month_text}လ"
    if year_text:
        return f"{year_text} ခုနှစ်" if with_year_word else year_text
    if month_text:
        return f"{month_text}လ"
    return ""


def year_label(year_from, year_to, year_id):
    """Return a full Burmese period with both the start and end months."""
    start = _year_month_text(year_from, with_year_word=True)
    end = _year_month_text(year_to, with_year_word=not start)

    if start and end:
        return f"{start} မှ {end}အထိ"
    if start:
        return start
    if end:
        return end
    return f"ခုနှစ် #{year_id}"


def year_view(year):
    year_from = year.get("yearFrom")
    year_to = year.get("yearTo")
    start_month = MYANMAR_MONTHS.get(year_from.month, "") if year_from else ""
    end_month = MYANMAR_MONTHS.get(year_to.month, "") if year_to else ""
    start_year = (
        to_myanmar_number(year_from.year)
        if year_from
        else (to_myanmar_number(year_to.year) if year_to else "")
    )
    end_year = to_myanmar_number(year_to.year) if year_to else ""
    show_range = bool(
        year_from and year_to and year_from.year != year_to.year
    )
    return {
        **year,
        "label": year_label(year_from, year_to, year["yID"]),
        "startYear": start_year,
        "startMonth": start_month,
        "endYear": end_year,
        "endMonth": end_month,
        "showRange": show_range,
    }
