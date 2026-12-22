"""Display laboratory report dates consistently; never alter source metadata."""
from datetime import datetime


def report_date(value):
    if value is None:
        return ''
    text = str(value).strip()
    # Laboratory manifests use month/day/year. Do not reinterpret ambiguous
    # values as day/month/year or infer dates from file timestamps.
    dates = []
    for part in text.split(';'):
        part = part.strip()
        formatted = part
        for pattern in ('%Y-%m-%d', '%m/%d/%Y', '%Y/%m/%d'):
            try:
                formatted = datetime.strptime(part, pattern).date().isoformat()
                break
            except ValueError:
                pass
        else:
            if 'T' in part or ' ' in part:
                try:
                    formatted = datetime.fromisoformat(part.replace('Z', '+00:00')).date().isoformat()
                except ValueError:
                    pass  # Keep unavailable/unrecognised source values visible.
        if formatted not in dates:
            dates.append(formatted)
    return '; '.join(dates)


def report_metadata(metadata):
    return {**metadata, **{key: report_date(metadata[key])
                           for key in ('run_date', 'report_date') if key in metadata}}
