import requests
from bs4 import BeautifulSoup

URL = "https://www.tn.gov.in/scheme_list.php?dep_id=Mg=="

response = requests.get(
    URL,
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=30
)

print("Status Code:", response.status_code)

response.raise_for_status()

soup = BeautifulSoup(response.text, "html.parser")

print("\nPage Title:", soup.title.get_text(strip=True)
      if soup.title else "Not available")

print("\n--- Website Content ---\n")
print(soup.get_text(separator="\n", strip=True))

print("\n--- Available Links ---\n")

for link in soup.find_all("a", href=True):
    print(link.get_text(strip=True), "=>", link["href"])

with open("website.html", "w", encoding="utf-8") as file:
    file.write(response.text)

print("\nHTML saved successfully.")