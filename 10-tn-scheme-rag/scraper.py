import requests
import json
import time
import re

from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse, parse_qs
from pathlib import Path
from datetime import datetime, timezone


SOURCE_URL = (
    "https://www.tn.gov.in/scheme_list.php?dep_id=Mg=="
)

HEADERS = {
    "User-Agent": "Mozilla/5.0"
}

DATA_DIR = Path("data")

FIELD_MAPPING = {
    "Concerned Department": "department",
    "Concerned District": "district",
    "Organisation Name": "organisation",
    "Scheme Title/Name": "scheme_name",
    "Associated Scheme": "associated_scheme",
    "Sponsered By": "sponsored_by",
    "Funding Pattern": "funding_pattern",
    "Beneficiaries": "beneficiaries",
    "Types of Benefits": "benefit_type",
    "Eligibility criteria": "eligibility",
    "Income": "income",
    "Age From": "age_from",
    "Age To": "age_to",
    "Community": "community",
    "How To avail": "application_process",
    "Validity of the Scheme": "validity",
    "Introduced On": "introduced_on",
    "Description": "description",
    "Scheme Type": "scheme_type",
    "Uploaded File": "uploaded_file"
}


# Fetch website HTML
def fetch_page(url):

    response = requests.get(
        url,
        headers=HEADERS,
        timeout=30
    )

    response.raise_for_status()

    return BeautifulSoup(
        response.text,
        "html.parser"
    )


# Extract scheme links
def get_scheme_links():

    soup = fetch_page(SOURCE_URL)

    schemes = []
    seen_ids = set()

    for link in soup.select(
        'a[href*="scheme_details.php?id="]'
    ):

        scheme_name = " ".join(
            link.get_text(strip=True).split()
        )

        scheme_url = urljoin(
            SOURCE_URL,
            link["href"]
        )

        query = parse_qs(
            urlparse(scheme_url).query
        )

        scheme_id = query.get("id", [""])[0]

        if not scheme_id or scheme_id in seen_ids:
            continue

        seen_ids.add(scheme_id)

        schemes.append({
            "scheme_id": scheme_id,
            "scheme_name": scheme_name,
            "source_url": scheme_url
        })

    return schemes


# Clean extracted text
def clean_text(value):

    value = re.sub(r"\s+", " ", value).strip()

    if value.lower() in ["", "-", "na", "n/a"]:
        return ""

    return value


# Extract individual scheme details
def extract_scheme_details(scheme):

    soup = fetch_page(scheme["source_url"])

    text = soup.get_text(
        separator="\n",
        strip=True
    )

    # Remove header and footer content
    start = text.find("Concerned Department:")
    end = text.find("Content owned and Maintained by:")

    if start == -1:
        raise ValueError("Scheme details not found")

    text = text[start:end if end != -1 else len(text)]

    # Initialize all fields
    details = {
        field: ""
        for field in FIELD_MAPPING.values()
    }

    details.update(scheme)

    mapping = {
        key.lower(): value
        for key, value in FIELD_MAPPING.items()
    }

    current_field = None
    field_values = {}

    # Process each line individually
    for line in text.splitlines():

        line = line.strip()

        if not line:
            continue

        # Ignore section headings
        if line.lower() == "scheme details:":
            current_field = None
            continue

        # Separate field label and value
        label, separator, value = line.partition(":")

        label = label.strip().lower()

        # Check whether this is a known field
        if separator and label in mapping:

            current_field = mapping[label]

            field_values[current_field] = []

            if value.strip():
                field_values[current_field].append(
                    value.strip()
                )

        elif current_field:

            field_values[current_field].append(line)

    # Combine multiline field values
    for field, values in field_values.items():

        value = clean_text(" ".join(values))

        if field == "scheme_name" and not value:
            continue

        details[field] = value

    details["scraped_at"] = datetime.now(
        timezone.utc
    ).isoformat()

    if not details["description"] and not details["funding_pattern"]:
        raise ValueError("Insufficient scheme content")

    return details

# Save data as JSON
def save_json(data, filename):

    DATA_DIR.mkdir(exist_ok=True)

    with open(
        DATA_DIR / filename,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=4
        )


# Scrape all schemes
def scrape_all_schemes():

    schemes = get_scheme_links()

    save_json(schemes, "scheme_links.json")

    results = []
    failed = []

    total = len(schemes)

    print(f"Total schemes found: {total}\n")

    for index, scheme in enumerate(schemes, 1):

        print(
            f"[{index}/{total}] "
            f"{scheme['scheme_name']}"
        )

        try:

            details = extract_scheme_details(scheme)

            results.append(details)

            print("    Success")

        except Exception as error:

            print(f"    Failed: {error}")

            failed.append({
                **scheme,
                "error": str(error)
            })

        # Avoid sending continuous requests
        time.sleep(1.5)

    save_json(results, "schemes.json")
    save_json(failed, "failed_schemes.json")

    print("\n--- Scraping Summary ---")
    print(f"Total: {total}")
    print(f"Successful: {len(results)}")
    print(f"Failed: {len(failed)}")

    return results


if __name__ == "__main__":

    scrape_all_schemes()