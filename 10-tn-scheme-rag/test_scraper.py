import json

from scraper import (
    get_scheme_links,
    extract_scheme_details
)

schemes = get_scheme_links()

first_scheme = schemes[0]

details = extract_scheme_details(first_scheme)

print(
    json.dumps(
        details,
        indent=4,
        ensure_ascii=False
    )
)