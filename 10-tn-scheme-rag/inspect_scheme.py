from scraper import fetch_page

URL = (
    "https://www.tn.gov.in/"
    "scheme_details.php?id=MTU2Ng=="
)

soup = fetch_page(URL)

print("\n--- Scheme Details ---\n")

print(soup.get_text(separator="\n", strip=True))

with open("scheme_details.html", "w", encoding="utf-8") as file:
    file.write(str(soup))

print("\nScheme HTML saved successfully.")