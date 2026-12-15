
import asyncio
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from playwright.async_api import async_playwright

UEFA_URL = "https://www.uefa.com/nationalassociations/uefarankings/club/"

LOGOS = {
    "bayern munchen": "5",
    "bayern munich": "5",
    "arsenal": "57",
    "real madrid": "86",
    "paris": "524",
    "paris saint germain": "524",
    "inter": "108",
    "man city": "65",
    "manchester city": "65",
    "barcelona": "81",
    "liverpool": "64",
    "b dortmund": "4",
    "borussia dortmund": "4",
    "leverkusen": "3",
    "bayer leverkusen": "3",
    "atleti": "78",
    "atletico madrid": "78",
    "chelsea": "61",
    "juventus": "109",
    "milan": "98",
    "ac milan": "98",
    "roma": "100",
    "benfica": "1903",
    "porto": "503",
    "aston villa": "58"
}

COUNTRIES = {
    "germany": ("Germany", "de"),
    "england": ("England", "gb-eng"),
    "spain": ("Spain", "es"),
    "france": ("France", "fr"),
    "italy": ("Italy", "it"),
    "portugal": ("Portugal", "pt"),
    "netherlands": ("Netherlands", "nl"),
    "belgium": ("Belgium", "be"),
    "turkiye": ("Türkiye", "tr"),
    "turkey": ("Türkiye", "tr"),
    "scotland": ("Scotland", "gb-sct"),
    "austria": ("Austria", "at"),
    "switzerland": ("Switzerland", "ch"),
    "ukraine": ("Ukraine", "ua"),
    "greece": ("Greece", "gr"),
    "denmark": ("Denmark", "dk"),
    "sweden": ("Sweden", "se"),
    "norway": ("Norway", "no"),
    "croatia": ("Croatia", "hr"),
    "czechia": ("Czechia", "cz"),
    "poland": ("Poland", "pl"),
    "romania": ("Romania", "ro"),
    "serbia": ("Serbia", "rs"),
    "hungary": ("Hungary", "hu"),
    "ireland": ("Ireland", "ie"),
    "israel": ("Israel", "il"),
    "cyprus": ("Cyprus", "cy"),
    "bulgaria": ("Bulgaria", "bg"),
    "finland": ("Finland", "fi"),
    "slovakia": ("Slovakia", "sk"),
    "slovenia": ("Slovenia", "si"),
    "azerbaijan": ("Azerbaijan", "az"),
    "kazakhstan": ("Kazakhstan", "kz"),
    "armenia": ("Armenia", "am"),
    "georgia": ("Georgia", "ge"),
    "latvia": ("Latvia", "lv"),
    "lithuania": ("Lithuania", "lt"),
    "luxembourg": ("Luxembourg", "lu"),
    "malta": ("Malta", "mt"),
    "moldova": ("Moldova", "md"),
    "albania": ("Albania", "al"),
    "kosovo": ("Kosovo", "xk"),
    "belarus": ("Belarus", "by"),
    "estonia": ("Estonia", "ee"),
    "faroe islands": ("Faroe Islands", "fo"),
    "gibraltar": ("Gibraltar", "gi"),
    "liechtenstein": ("Liechtenstein", "li"),
    "montenegro": ("Montenegro", "me")
}


def normalize(value):
    value = unicodedata.normalize("NFKD", str(value))
    value = "".join(
        c for c in value
        if not unicodedata.combining(c)
    )
    value = value.casefold()
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return " ".join(value.split())


async def read_uefa_page():
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            headless=True
        )

        page = await browser.new_page(
            locale="en-GB",
            viewport={"width": 1440, "height": 1000}
        )

        response = await page.goto(
            UEFA_URL,
            wait_until="domcontentloaded",
            timeout=120000
        )

        if response and response.status >= 400:
            raise RuntimeError(
                f"UEFA returned HTTP {response.status}"
            )

        await page.wait_for_timeout(10000)

        page_text = await page.locator("body").inner_text()

        await browser.close()

        return page_text


def extract_top_ten(page_text):
    lines = [
        line.strip()
        for line in page_text.splitlines()
        if line.strip()
    ]

    clubs = []

    for i in range(len(lines) - 3):

        if not re.fullmatch(r"\d{1,2}", lines[i]):
            continue

        position = int(lines[i])

        if position < 1 or position > 10:
            continue

        name = lines[i + 1]
        association = lines[i + 2]

        country_key = normalize(association)

        if country_key not in COUNTRIES:
            continue

        # Read the numerical statistics after the country.
        values = []
        j = i + 3

        while j < len(lines):
            value = lines[j].strip()

            if re.fullmatch(r"\d+(?:[.,]\d+)?", value):
                values.append(value)

            elif value == "-":
                values.append(value)

            else:
                break

            j += 1

        # UEFA table contains season values, total coefficient
        # and association coefficient. Total is second-last.
        if len(values) < 2:
            continue

        points_text = values[-2]

        if points_text == "-":
            continue

        points = float(points_text.replace(",", "."))

        country, flag = COUNTRIES[country_key]

        clubs.append({
            "position": position,
            "name": name,
            "country": country,
            "flag": flag,
            "logo": LOGOS.get(normalize(name), ""),
            "points": points
        })

    # Keep one entry for each position.
    unique = {}

    for club in clubs:
        unique[club["position"]] = club

    result = [
        unique[position]
        for position in range(1, 11)
        if position in unique
    ]

    if len(result) != 10:
        raise RuntimeError(
            "Could not extract all 10 UEFA clubs. "
            "The page text format may have changed. "
            f"Found only {len(result)} clubs. "
            "ranking.json was not overwritten."
        )

    return result


async def main():
    print("Opening official UEFA ranking page...")

    page_text = await read_uefa_page()

    print("Reading ranking information...")

    ranking = extract_top_ten(page_text)

    output = {
        "updatedAt": datetime.now(
            timezone.utc
        ).isoformat(),

        "source": UEFA_URL,

        "ranking": ranking
    }

    Path("ranking.json").write_text(
        json.dumps(
            output,
            ensure_ascii=False,
            indent=2
        ) + "\n",
        encoding="utf-8"
    )

    print("Successfully saved UEFA Top 10:")

    for club in ranking:
        print(
            f'{club["position"]}. '
            f'{club["name"]} - '
            f'{club["points"]:.3f}'
        )


if __name__ == "__main__":
    asyncio.run(main())
