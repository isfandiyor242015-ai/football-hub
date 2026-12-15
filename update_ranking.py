
import asyncio
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from playwright.async_api import async_playwright


# ==========================================
# UEFA CURRENT SEASON RANKING
# ==========================================

UEFA_URL = (
    "https://www.uefa.com/"
    "nationalassociations/uefarankings/club/seasons/"
)

SEASON = "2026/27"


# ==========================================
# CLUB LOGOS
# ==========================================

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


# ==========================================
# COUNTRIES AND FLAGS
# ==========================================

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


# ==========================================
# TEXT NORMALIZATION
# ==========================================

def normalize(value):
    value = unicodedata.normalize("NFKD", str(value))

    value = "".join(
        c for c in value
        if not unicodedata.combining(c)
    )

    value = value.casefold()

    value = re.sub(
        r"[^a-z0-9]+",
        " ",
        value
    )

    return " ".join(value.split())


# ==========================================
# READ OFFICIAL UEFA PAGE
# ==========================================

async def read_uefa_page():

    async with async_playwright() as playwright:

        browser = await playwright.chromium.launch(
            headless=True
        )

        try:

            page = await browser.new_page(
                locale="en-GB",
                viewport={
                    "width": 1440,
                    "height": 1200
                }
            )

            print("Opening UEFA website...")

            response = await page.goto(
                UEFA_URL,
                wait_until="domcontentloaded",
                timeout=120000
            )

            if response and response.status >= 400:
                raise RuntimeError(
                    f"UEFA HTTP error: {response.status}"
                )

            # Wait for the dynamic ranking table.
            await page.wait_for_timeout(10000)

            page_text = await page.locator(
                "body"
            ).inner_text()

            if not page_text.strip():
                raise RuntimeError(
                    "UEFA page returned empty content."
                )

            if SEASON not in page_text:
                raise RuntimeError(
                    f"Expected season {SEASON} "
                    "was not found on the UEFA page."
                )

            return page_text

        finally:

            await browser.close()


# ==========================================
# EXTRACT CURRENT SEASON TOP 10
# ==========================================

def extract_top_ten(page_text):

    lines = [
        line.strip()
        for line in page_text.splitlines()
        if line.strip()
    ]

    clubs = {}

    print("Extracting UEFA ranking...")

    for i in range(len(lines) - 5):

        # Position
        if not re.fullmatch(r"\d{1,2}", lines[i]):
            continue

        position = int(lines[i])

        if not 1 <= position <= 10:
            continue

        # Expected row:
        #
        # Position
        # Club
        # Country
        # Competition
        # Matches
        # Points

        name = lines[i + 1]
        association = lines[i + 2]
        competition = lines[i + 3]
        matches_text = lines[i + 4]
        points_text = lines[i + 5]

        # Validate country.
        country_key = normalize(association)

        if country_key not in COUNTRIES:
            continue

        # Validate UEFA competition.
        if not re.search(
            r"(?:UEFA\s+)?"
            r"(?:Champions League|Europa League|Conference League)",
            competition,
            re.IGNORECASE
        ):
            continue

        # Validate matches.
        if not re.fullmatch(
            r"\d+",
            matches_text
        ):
            continue

        # Validate points.
        if not re.fullmatch(
            r"\d+(?:[.,]\d{1,3})?",
            points_text
        ):
            continue

        matches = int(matches_text)

        points = float(
            points_text.replace(",", ".")
        )

        if points < 0 or points > 100:
            raise RuntimeError(
                f"Invalid points for {name}: {points}"
            )

        country, flag = COUNTRIES[country_key]

        club = {
            "position": position,
            "name": name,
            "country": country,
            "flag": flag,
            "logo": LOGOS.get(
                normalize(name),
                ""
            ),
            "points": points
        }

        # Protect against duplicate entries.
        if position in clubs:

            if clubs[position] != club:
                raise RuntimeError(
                    f"Conflicting data for position {position}"
                )

            continue

        clubs[position] = club

    # Check that all ten positions exist.
    expected = set(range(1, 11))

    if set(clubs.keys()) != expected:

        missing = sorted(
            expected - set(clubs.keys())
        )

        raise RuntimeError(
            "Could not extract all ten clubs. "
            f"Missing positions: {missing}. "
            "Old ranking.json was preserved."
        )

    ranking = [
        clubs[position]
        for position in range(1, 11)
    ]

    # Verify descending points.
    for i in range(len(ranking) - 1):

        if (
            ranking[i]["points"]
            < ranking[i + 1]["points"]
        ):
            raise RuntimeError(
                "Ranking order validation failed. "
                "Old ranking.json was preserved."
            )

    # Verify unique club names.
    names = [
        normalize(club["name"])
        for club in ranking
    ]

    if len(names) != len(set(names)):
        raise RuntimeError(
            "Duplicate clubs detected."
        )

    return ranking


# ==========================================
# SAVE RANKING JSON
# ==========================================

async def main():

    print("=" * 45)
    print("FOOTBALL HUB")
    print(f"UEFA CURRENT SEASON RANKING {SEASON}")
    print("=" * 45)

    # Read UEFA page.
    page_text = await read_uefa_page()

    # Extract ranking.
    ranking = extract_top_ten(page_text)

    # Prepare output.
    output = {
        "season": SEASON,

        "updatedAt": datetime.now(
            timezone.utc
        ).isoformat(),

        "source": UEFA_URL,

        "ranking": ranking
    }

    # Save only after all validation succeeds.
    Path("ranking.json").write_text(
        json.dumps(
            output,
            ensure_ascii=False,
            indent=2
        ) + "\n",
        encoding="utf-8"
    )

    print()
    print("RANKING SUCCESSFULLY UPDATED")
    print("-" * 45)

    for club in ranking:

        print(
            f'{club["position"]}. '
            f'{club["name"]} '
            f'({club["country"]}) - '
            f'{club["points"]:.3f} points'
        )

    print("-" * 45)
    print("ranking.json saved successfully.")


# ==========================================
# START PROGRAM
# ==========================================

if __name__ == "__main__":

    asyncio.run(main())
