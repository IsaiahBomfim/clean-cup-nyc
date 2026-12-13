# Run with: streamlit run app.py
#
#[DEPLOY]
# Link: [PASTE YOUR STREAMLIT COMMUNITY CLOUD LINK HERE]
#
# How I handled deployment issues:
# - Files: I used Path(__file__).parent to build the path to data/, so the CSV is found
#   on Streamlit Cloud the same way it is on my laptop (no C:\Users\... paths).
# - Dependencies: requirements.txt lists streamlit and pandas so Streamlit Cloud installs
#   them. PyDeck and Altair come with Streamlit, so they don't need their own lines.
# - Hidden folder: GitHub's upload page skipped the .streamlit folder (it starts with a dot),
#   so the theme colors were missing online. I made .streamlit/config.toml on GitHub by hand.
# - Favorites file: Streamlit Cloud erases files when the app restarts, so favorites.csv
#   doesn't last online. It works fine when the app runs on a computer.
"""
Clean Cup NYC: Find a Clean Coffee Spot in Manhattan

Isaiah Bomfim
CS 230, Section 5
Dataset:  Manhattan coffee shop health inspections (NYC DOHMH restaurant
          inspection results, filtered to Coffee/Tea shops in Manhattan)
Claude Code used as a coding partner

Intended user: someone who lives or works in Manhattan and loves coffee, and
wants to know if a coffee shop is clean BEFORE it becomes their regular spot.
Anyone can use it, though.

Three questions the app answers (each one changes with user input):
  1. In my zip code, which coffee shops have a Clean Score of at least X?
  2. Which coffee chains are the cleanest, and how does a chain I pick compare?
  3. In my neighborhood, what kinds of problems do inspectors find most often,
     and how many of them are critical?

Only Streamlit, Pandas, and Python's built-in modules are used. (PyDeck and
Altair come installed with Streamlit, so nothing extra has to be installed.)
"""

import csv
import difflib
from datetime import date
from pathlib import Path

import altair as alt
import pandas as pd
import pydeck as pdk
import streamlit as st

# ---------------------------------------------------------------------------
# Files and settings
# ---------------------------------------------------------------------------
# Paths are built from the folder this file lives in, so the app works on any
# computer (and on Streamlit Community Cloud) as long as the data folder is
# next to app.py.
APP_FOLDER = Path(__file__).parent
DATA_FILE = APP_FOLDER / "data" / "manhattan_coffee_shop_violations.csv"
FAVORITES_FILE = APP_FOLDER / "data" / "favorites.csv"
FAVORITE_FIELDS = ["camis", "name", "address", "zip", "saved_clean_score", "saved_on"]


# ---------------------------------------------------------------------------
# Look and feel: change colors HERE and the whole app follows.
# (Sliders, toggles and checkboxes use .streamlit/config.toml, so update primaryColor there too.)
# ---------------------------------------------------------------------------
THEME = {
    "espresso": "#2B1B12",   # headlines, logo cup, main chart bars
    "crema": "#C8A27A",      # light accents, second chart color
    "milk": "#FBF7F1",       # page background
    "accent": "#B5562E",     # buttons, highlights, active tab
    "ink": "#2E2620",        # body text
    "muted": "#8A7D73",      # small print
    "rule": "#E4D9CC",       # thin divider lines
}
COFFEE_BROWN = THEME["espresso"]
LATTE = THEME["crema"]
HIGHLIGHT_RED = THEME["accent"]

# The four features listed on the opening page (each one has an "Open" button).
FEATURES = [
    {"page": "Find a clean spot",
     "question": "Which coffee shops near me are actually clean?",
     "how": "Type your zip code, choose a minimum Clean Score, and see every match on a map."},
    {"page": "Compare chains",
     "question": "Is Starbucks cleaner than Dunkin'?",
     "how": "Rank the chains by Clean Score, A grades, or critical violations, then look up any chain."},
    {"page": "What inspectors find",
     "question": "What goes wrong in my neighborhood?",
     "how": "See the most common problems by neighborhood, including where pests were found."},
    {"page": "My favorites",
     "question": "Did my regular spot get worse?",
     "how": "Save shops and see whether their score has changed since you saved them."},
]

# Coffee cup logo. The three steam lines rise and fade on a loop (CSS animation in add_styles).
LOGO_HTML = """
<div class="brand">
  <svg class="cup" viewBox="0 0 64 64" width="52" height="52" aria-hidden="true">
    <path class="steam s1" d="M22 24 C18 19, 26 16, 22 9"/>
    <path class="steam s2" d="M30 24 C26 18, 34 15, 30 7"/>
    <path class="steam s3" d="M38 24 C34 19, 42 16, 38 9"/>
    <path class="cup-body" d="M12 29 H48 V33 A18 17 0 0 1 12 33 Z"/>
    <path class="cup-handle" d="M47 33 H51 A6 6 0 0 1 51 45 H45"/>
    <ellipse class="saucer" cx="30" cy="55" rx="24" ry="3"/>
  </svg>
  <div class="wordmark">Clean Cup<span>NYC</span></div>
</div>
"""


def show_html(html):
    """Show raw HTML. Lines are joined first so Markdown doesn't treat indented HTML as code."""
    st.markdown(" ".join(line.strip() for line in html.splitlines()), unsafe_allow_html=True)


def stretch(draw, *args, **kwargs):
    """Draw a chart or table at full width on old AND new Streamlit versions.

    New versions want width="stretch"; older ones only know use_container_width=True.
    Try the new way first and fall back to the old way if this Streamlit doesn't support it.
    """
    try:
        return draw(*args, width="stretch", **kwargs)
    except Exception:
        return draw(*args, use_container_width=True, **kwargs)


def section_columns(number, label):
    """Start a numbered section on the opening page. Returns (number column, content column)."""
    show_html("<hr class='section-rule'>")
    number_col, text_col = st.columns([1, 5], gap="large")
    number_col.markdown(f"<p class='sec-num'>{number}</p><p class='sec-label'>{label}</p>",
                        unsafe_allow_html=True)
    return number_col, text_col


def add_styles():
    """All the custom CSS for the app. Colors come from the THEME dictionary."""
    css_colors = "".join(f"--{name}: {value};" for name, value in THEME.items())
    show_html(f"""
    <style>
    :root {{ {css_colors} }}
    .stApp {{ background: var(--milk); color: var(--ink); }}
    header[data-testid="stHeader"] {{ background: transparent; }}
    [data-testid="stSidebar"], [data-testid="collapsedControl"],
    [data-testid="stSidebarCollapsedControl"] {{ display: none; }}
    .block-container {{ padding-top: 1.2rem; max-width: 1200px; }}
    h1, h2, h3 {{ font-family: Georgia, "Iowan Old Style", "Times New Roman", serif !important; color: var(--espresso); }}

    /* ---- logo ---- */
    .brand {{ display: flex; align-items: center; gap: 10px; }}
    .cup {{ overflow: visible; }}
    .cup .cup-body {{ fill: var(--espresso); }}
    .cup .cup-handle {{ fill: none; stroke: var(--espresso); stroke-width: 3.5; }}
    .cup .saucer {{ fill: var(--crema); }}
    .cup .steam {{ fill: none; stroke: var(--crema); stroke-width: 2.6; stroke-linecap: round;
                   opacity: 0; transform-box: fill-box; transform-origin: bottom center;
                   animation: rise 2.7s ease-in-out infinite; }}
    .cup .s2 {{ animation-delay: 0.9s; }}
    .cup .s3 {{ animation-delay: 1.8s; }}
    @keyframes rise {{
        0%   {{ opacity: 0;   transform: translateY(5px) scaleY(0.7); }}
        35%  {{ opacity: 0.9; }}
        100% {{ opacity: 0;   transform: translateY(-7px) scaleY(1.15) skewX(-6deg); }}
    }}
    @media (prefers-reduced-motion: reduce) {{ .cup .steam {{ animation: none; opacity: 0.6; }} }}
    .wordmark {{ font-family: Georgia, serif; font-size: 1.45rem; font-weight: 700;
                 color: var(--espresso); line-height: 1; letter-spacing: -0.01em; }}
    .wordmark span {{ display: block; font-family: sans-serif; font-size: 0.68rem; font-weight: 600;
                      letter-spacing: 0.32em; color: var(--accent); margin-top: 4px; }}

    /* ---- top menu (a horizontal radio styled as tabs) ----
       Old Streamlit builds radio buttons as label[data-baseweb="radio"], new Streamlit as
       [data-testid="stRadioOption"], so each rule lists both. */
    .st-key-topnav [data-testid="stElementContainer"], .st-key-topnav .stRadio {{ width: 100% !important; }}
    .st-key-topnav div[role="radiogroup"] {{ display: flex; justify-content: flex-end;
        gap: 0.3rem 1.6rem; flex-wrap: wrap; }}
    .st-key-topnav label[data-baseweb="radio"] > div:first-child,
    .st-key-topnav [data-testid="stRadioOption"] > div > div:not([data-testid="stMarkdownContainer"]) {{
        display: none !important; }}
    .st-key-topnav label[data-baseweb="radio"], .st-key-topnav [data-testid="stRadioOption"] {{
        padding: 6px 0; margin: 0; border-bottom: 2px solid transparent; cursor: pointer; }}
    .st-key-topnav label p {{ font-size: 1rem !important; color: var(--muted); }}
    .st-key-topnav label:hover p {{ color: var(--espresso); }}
    .st-key-topnav label:has(input:checked) {{ border-bottom-color: var(--accent) !important; }}
    .st-key-topnav label:has(input:checked) p {{ color: var(--espresso); font-weight: 700; }}
    hr.topline {{ margin: 0.2rem 0 1.4rem 0; border: none; border-top: 1px solid var(--rule); }}

    /* ---- buttons ---- */
    .stButton button[kind="primary"] {{ background: var(--accent); border: none; border-radius: 999px;
        padding: 0.55rem 1.6rem; font-weight: 700; letter-spacing: 0.02em; }}
    .stButton button[kind="primary"]:hover {{ background: var(--espresso); }}
    [class*="st-key-feature_"] .stButton button {{ background: transparent; border: none;
        color: var(--accent); font-weight: 700; padding: 0; }}
    [class*="st-key-feature_"] .stButton button:hover {{ color: var(--espresso); text-decoration: underline; }}

    /* ---- opening page ---- */
    .kicker {{ text-transform: uppercase; letter-spacing: 0.18em; font-size: 0.78rem !important;
               color: var(--accent); font-weight: 700; margin: 1.5rem 0 0.4rem; }}
    h1.hero {{ font-size: clamp(2.2rem, 4.6vw, 3.9rem) !important; line-height: 1.05 !important; font-weight: 700 !important;
               letter-spacing: -0.02em; margin: 0 0 1rem; padding: 0; }}
    h1.hero em {{ color: var(--accent); }}
    .lead {{ font-size: 1.2rem !important; max-width: 46rem; color: var(--ink); line-height: 1.55; }}
    .dateline {{ display: flex; flex-wrap: wrap; gap: 0.4rem 2.2rem; margin: 1.6rem 0 0.5rem;
                 padding: 0.7rem 0; border-top: 1px solid var(--espresso);
                 border-bottom: 1px solid var(--espresso); font-size: 0.95rem; color: var(--muted); }}
    .dateline b {{ color: var(--espresso); font-size: 1.05rem; }}
    hr.section-rule {{ margin: 2.6rem 0 1.2rem; border: none; border-top: 1px solid var(--rule); }}
    .sec-num {{ font-family: Georgia, serif !important; font-size: 4.2rem !important; line-height: 0.9 !important; margin: 0 !important;
                color: var(--crema); font-weight: 700; }}
    .sec-label {{ text-transform: uppercase; letter-spacing: 0.16em; font-size: 0.78rem !important;
                  font-weight: 700; color: var(--espresso); margin-top: 0.4rem; }}
    [class*="st-key-feature_"] {{ border-bottom: 1px dotted var(--rule); padding-bottom: 0.3rem; }}
    .feat-name {{ font-family: Georgia, serif !important; font-weight: 700; font-size: 1.15rem !important;
                  color: var(--espresso); margin: 0; }}
    .feat-q {{ font-style: italic; margin: 0; color: var(--ink); }}
    .feat-how {{ font-size: 0.9rem !important; color: var(--muted); margin: 0; }}

    /* ---- grade scale ---- */
    .scale {{ position: relative; display: flex; height: 38px; margin: 0.6rem 0 3.2rem;
              border-radius: 3px; overflow: visible; }}
    .band {{ display: flex; align-items: center; padding-left: 10px; color: white;
             font-size: 0.82rem; font-weight: 700; white-space: nowrap; overflow: hidden; }}
    .band-c {{ background: #C0503F; }} .band-b {{ background: #E3A13B; }} .band-a {{ background: #3E8E5E; }}
    .marker {{ position: absolute; top: 38px; height: 12px; border-left: 2px solid var(--espresso); }}
    .marker span {{ position: absolute; top: 10px; left: -1px; transform: translateX(-100%);
                    white-space: nowrap; font-size: 0.8rem; color: var(--espresso); padding-right: 6px; }}
    </style>
    """)


# What each NYC letter grade means, plus a map color (red, green, blue).
GRADE_INFO = {
    "A": {"label": "A", "color": [46, 139, 87], "meaning": "0 to 13 penalty points (Clean Score 87 to 100)"},
    "B": {"label": "B", "color": [230, 160, 30], "meaning": "14 to 27 penalty points (Clean Score 73 to 86)"},
    "C": {"label": "C", "color": [200, 50, 40], "meaning": "28 or more penalty points (Clean Score 72 or lower)"},
    "N": {"label": "Not yet graded", "color": [120, 120, 120], "meaning": "Inspected, but no grade given yet"},
    "Z": {"label": "Grade pending", "color": [150, 110, 180], "meaning": "Waiting on a re-inspection or hearing"},
    "None": {"label": "No grade posted", "color": [90, 90, 90], "meaning": "Some inspection types don't give grades"},
}

# NYC "Neighborhood Tabulation Area" codes in the data, turned into real names.
NEIGHBORHOODS = {
    "MN01": "Marble Hill-Inwood", "MN03": "Central Harlem North", "MN04": "Hamilton Heights",
    "MN06": "Manhattanville", "MN09": "Morningside Heights", "MN11": "Central Harlem South",
    "MN12": "Upper West Side", "MN13": "Chelsea-Flatiron-Union Square", "MN14": "Lincoln Square",
    "MN15": "Hell's Kitchen (Clinton)", "MN17": "Midtown-Midtown South", "MN19": "Turtle Bay-East Midtown",
    "MN20": "Murray Hill-Kips Bay", "MN21": "Gramercy", "MN22": "East Village",
    "MN23": "West Village", "MN24": "SoHo-TriBeCa-Little Italy", "MN25": "Battery Park City-Lower Manhattan",
    "MN27": "Chinatown", "MN28": "Lower East Side", "MN31": "Lenox Hill-Roosevelt Island",
    "MN32": "Yorkville", "MN33": "East Harlem South", "MN34": "East Harlem North",
    "MN35": "Washington Heights North", "MN36": "Washington Heights South",
    "MN40": "Upper East Side-Carnegie Hill", "MN50": "Stuyvesant Town-Cooper Village",
    "MN99": "Parks and other areas",
}

# Many locations of the same chain are spelled differently in the data
# ("STARBUCKS COFFEE #55085", "STARBUCKS (BNY MELLON)" ...). If a cleaned name
# starts with one of these keys, it gets the chain name on the right.
CHAIN_ALIASES = {
    "STARBUCK": "Starbucks",  # also catches typos like "STARBUCK"
    "DUNKIN": "Dunkin'",
    "BLANK STREET": "Blank Street Coffee",
    "JOE & THE JUICE": "Joe & The Juice",
    "JOE COFFEE": "Joe Coffee",
    "GREGORY'S": "Gregory's Coffee",
    "GREGORYS": "Gregory's Coffee",
    "LA COLOMBE": "La Colombe",
    "BLUE BOTTLE": "Blue Bottle Coffee",
    "BIRCH COFFEE": "Birch Coffee",
    "GROUND CENTRAL": "Ground Central Coffee",
    "THINK COFFEE": "Think Coffee",
    "787 COFFEE": "787 Coffee",
    "MATTO": "Matto Espresso",
    "LE PAIN QUOTIDIEN": "Le Pain Quotidien",
    "CAFE GRUMPY": "Cafe Grumpy",
    "BLUESTONE LANE": "Bluestone Lane",
    "PRET A MANGER": "Pret A Manger",
}

# Violation codes start with two digits that tell you the type of problem.
VIOLATION_CATEGORIES = {
    "02": "Food temperature",
    "03": "Food source & water",
    "04": "Food handling & contamination",
    "05": "Facility setup (sinks, toilets, equipment)",
    "06": "Worker hygiene & sanitizing",
    "08": "Pest prevention & garbage",
    "09": "Food storage & surfaces",
    "10": "General upkeep (plumbing, lighting, cleaning)",
    "15": "Required signs",
    "16": "Menu & nutrition labels",
    "18": "Paperwork & posted notices",
    "19": "Plastic straw rules",
    "20": "Required signs",
    "28": "Nuisance & pest-control contract",
}
# These codes mean pests were actually seen, which a coffee drinker cares about
# most, so they get their own category.
PEST_CODES = {"04K", "04L", "04M", "04N", "04O"}
PEST_CATEGORY = "Pests seen (rats, mice, roaches, flies)"

# Ways to sort the results on the "Find a clean spot" page:
# label -> (column to sort by, sort smallest first?)
SORT_OPTIONS = {
    "Cleanest first": ("clean_score", False),
    "Fewest critical violations": ("critical", True),
    "Most recently inspected": ("inspection_date", False),
}

#[DICT_DRIVEN] AUGMENT - added "Average violations per location" to the AI's dictionary
# This dictionary runs the whole "Compare chains" page. The radio button options are
# its keys, and each entry says which column to average, the units for the chart
# title, how to format the numbers, and whether a high or low number is better.
# I added the 4th entry myself. I didn't have to change any other code: the radio
# button, chart title, units, and sorting all picked it up automatically.
# Example: picking "Average violations per location" -> averages the "violations"
# column per chain -> chart titled "Average violations per location by chain",
# sorted with the lowest (best) chain on top because higher_is_better is False.
CHAIN_METRICS = {
    "Average Clean Score": {
        "column": "clean_score",
        "unit": "points out of 100",
        "format": ".1f",
        "higher_is_better": True,
        "description": "The typical Clean Score across a chain's locations.",
    },
    "% of locations graded A": {
        "column": "is_grade_a",
        "unit": "% of locations",
        "format": ".0f",
        "higher_is_better": True,
        "description": "Out of all the chain's locations, how many currently have an A.",
    },
    "Critical violations per location": {
        "column": "critical",
        "unit": "critical violations per shop",
        "format": ".2f",
        "higher_is_better": False,
        "description": "Critical violations are the ones most likely to make someone sick. Lower is better.",
    },
    "Average violations per location": {
        "column": "violations",
        "unit": "violations per shop",
        "format": ".2f",
        "higher_is_better": False,
        "description": "Every violation counts here, critical or not. Fewer is better.",
    },
}


# ---------------------------------------------------------------------------
# Cleaning helpers
# ---------------------------------------------------------------------------
def capitalize_words(text):
    """Turn 'GREGORY'S COFFEE' into "Gregory's Coffee" (.title() would give 'Gregory'S')."""
    return " ".join(word.capitalize() for word in text.split())


#[STR_CLEAN] IDENTIFY & EXPLAIN
# The same chain is spelled tons of different ways in the "dba" column, like
# "STARBUCKS COFFEE #55085" and "STARBUCKS (BNY MELLON)". If I didn't clean it, the
# chain chart would show a bunch of separate Starbucks with 1 location each.
# Steps: make it all caps and strip the edges, cut everything after #, (, - or /,
# squash extra spaces with split + join, then check if it starts with a known chain.
# Example (real row in the data): "STARBUCKS COFFEE # 26528" -> cut at "#"
# -> "STARBUCKS COFFEE " -> squash spaces -> "STARBUCKS COFFEE"
# -> starts with "STARBUCK" -> "Starbucks"
# Example: "#123" -> "" after cutting -> "Unknown" (instead of crashing)
def clean_chain_name(raw_name):
    """Turn a messy shop name into a chain name, e.g. 'STARBUCKS COFFEE #55085' -> 'Starbucks'."""
    name = str(raw_name).upper().strip()
    name = name.replace("’", "'").replace("‘", "'")
    # Cut off store numbers and extra notes: "#123", "(BNY MELLON)", " - CHARTWELLS", "/ BASKIN"
    for separator in ["#", "(", " - ", "/"]:
        name = name.split(separator)[0]
    name = " ".join(name.split())  # squash extra spaces
    name = name.strip(" -,.")
    if name == "":
        return "Unknown"
    for start, chain in CHAIN_ALIASES.items():
        if name.startswith(start):
            return chain
    return capitalize_words(name)


def clean_street(raw_street):
    """'WEST   32 STREET' -> 'West 32 Street'."""
    return " ".join(str(raw_street).split()).title()


def format_zip(raw_zip):
    """10001.0 -> '10001'. Missing zip codes become 'Unknown'."""
    if pd.isna(raw_zip):
        return "Unknown"
    return str(int(raw_zip))


def violation_category(code):
    """Put a violation code like '04M' into a plain-English group."""
    if pd.isna(code):
        return "No violation"
    if code in PEST_CODES:
        return PEST_CATEGORY
    return VIOLATION_CATEGORIES.get(str(code)[:2], "Other")


# ---------------------------------------------------------------------------
# Loading data
# ---------------------------------------------------------------------------
@st.cache_data
def load_data():
    """Read the CSV and return (violations table, one-row-per-shop table)."""
    raw = pd.read_csv(DATA_FILE)

    raw["chain"] = raw["dba"].apply(clean_chain_name)
    raw["display_name"] = raw["dba"].apply(capitalize_words)
    raw["address"] = (raw["building"].fillna("").astype(str).str.strip() + " "
                      + raw["street"].apply(clean_street)).str.strip()
    raw["zip"] = raw["zipcode"].apply(format_zip)
    raw["neighborhood"] = raw["nta"].map(NEIGHBORHOODS).fillna("Unknown neighborhood")
    raw["category"] = raw["violation_code"].apply(violation_category)
    raw["has_violation"] = raw["violation_code"].notna()
    raw["is_critical"] = raw["critical_flag"] == "Critical"
    raw["was_closed"] = raw["action"].str.contains("Closed by DOHMH", na=False)

    # Each shop has several rows (one per violation). Roll them up to one row per shop.
    shops = raw.groupby("camis").agg(
        name=("display_name", "first"),
        chain=("chain", "first"),
        address=("address", "first"),
        zip=("zip", "first"),
        neighborhood=("neighborhood", "first"),
        latitude=("latitude", "first"),
        longitude=("longitude", "first"),
        score=("score", "max"),
        grade=("grade", "first"),
        inspection_date=("inspection_date", "first"),
        violations=("has_violation", "sum"),
        critical=("is_critical", "sum"),
        was_closed=("was_closed", "max"),
    ).reset_index()

    shops["grade"] = shops["grade"].fillna("None")
    shops["grade_label"] = shops["grade"].map(lambda g: GRADE_INFO.get(g, GRADE_INFO["None"])["label"])
    # NYC scores are penalty points (lower = cleaner). Flip it so higher = cleaner.
    shops["clean_score"] = (100 - shops["score"]).clip(lower=0)
    shops["is_grade_a"] = (shops["grade"] == "A") * 100.0
    shops["inspection_date"] = pd.to_datetime(shops["inspection_date"], errors="coerce")
    # A few shops have 0 for latitude/longitude, which would put them in the ocean.
    bad_location = (shops["latitude"] == 0) | (shops["longitude"] == 0)
    shops.loc[bad_location, ["latitude", "longitude"]] = None

    violations = raw[raw["has_violation"]].copy()
    return violations, shops


# ---------------------------------------------------------------------------
# Reusable chart function
# ---------------------------------------------------------------------------
#[REUSE_FUNC] IDENTIFY & EXPLAIN
# One function makes all 3 bar charts in the app: grades on Home, chains on
# "Compare chains", and violation types on "What inspectors find". It has 5 default
# parameters (subtitle, color, value_format, best_on_top, highlight) so each page
# only changes what it needs.
# Example: the violations page calls it with color=LATTE and highlight=PEST_CATEGORY
# -> light brown bars with the "Pests seen" bar in red. The Home page leaves those
# out -> dark brown bars, nothing highlighted.
def make_bar_chart(data, label_col, value_col, title, value_title,
                   subtitle="", color=COFFEE_BROWN, value_format=",.0f",
                   best_on_top="high", highlight=None):
    """Build a customized horizontal bar chart with Altair.

    data         - a DataFrame with one row per bar
    label_col    - column with the bar names (chains, categories, grades ...)
    value_col    - column with the bar lengths
    title        - chart title; value_title - x-axis title (include units!)
    subtitle     - optional smaller line under the title
    color        - bar color (coffee brown unless told otherwise)
    value_format - how numbers show on the bars and in the tooltip
    best_on_top  - "high" puts the biggest value on top, "low" the smallest,
                   None keeps the order the data came in
    highlight    - optional label to color red (for example a searched chain)
    """
    if best_on_top == "high":
        sort_order = "-x"
    elif best_on_top == "low":
        sort_order = "x"
    else:
        sort_order = None

    if highlight is None:
        bar_color = alt.value(color)
    else:
        bar_color = alt.condition(alt.datum[label_col] == highlight,
                                  alt.value(HIGHLIGHT_RED), alt.value(color))

    base = alt.Chart(data).encode(
        y=alt.Y(f"{label_col}:N", sort=sort_order, title=None,
                axis=alt.Axis(labelLimit=260, labelFontSize=12)),
        x=alt.X(f"{value_col}:Q", title=value_title,
                axis=alt.Axis(grid=True, gridOpacity=0.3)),
    )
    bars = base.mark_bar(cornerRadiusEnd=4).encode(
        color=bar_color,
        tooltip=[alt.Tooltip(f"{label_col}:N", title="Name"),
                 alt.Tooltip(f"{value_col}:Q", title=value_title, format=value_format)],
    )
    labels = base.mark_text(align="left", dx=4, color="#333").encode(
        text=alt.Text(f"{value_col}:Q", format=value_format))

    return (bars + labels).properties(
        title=alt.TitleParams(title, subtitle=subtitle, anchor="start", fontSize=16),
        height=alt.Step(30),  # 30 pixels per bar, so every label fits
        background="transparent",
    )


# ---------------------------------------------------------------------------
# Input checking
# ---------------------------------------------------------------------------
#[AI_REWRITE]
#
# AI's version (commented out):
# def check_zip(zip_text, known_zips):
#     """Check a typed zip code.
#
#     Returns (zip_code, message). zip_code is None when the user wants all of
#     Manhattan OR when the input is bad; message is None when nothing is wrong.
#     """
#     zip_text = zip_text.strip()
#     if zip_text == "":
#         return None, None  # blank means "all of Manhattan"
#
#     try:
#         zip_number = int(zip_text)
#     except ValueError:
#         return None, f'"{zip_text}" isn\'t a zip code. Use numbers only, like 10001.'
#
#     if len(zip_text) != 5:
#         return None, f"Zip codes have 5 digits. You typed {len(zip_text)}."
#
#     if zip_text not in known_zips:
#         nearby = sorted(known_zips, key=lambda z: abs(int(z) - zip_number))[:3]
#         return None, (f"No coffee shops in the data for {zip_text}. Manhattan zip codes start "
#                       f"with 100 or 101. Closest ones with shops: {', '.join(nearby)}.")
#
#     return zip_text, None

# My version: same job, but with a regular loop instead of sorted() + lambda,
# and a comment on every step so I can explain it.
def check_zip(zip_text, known_zips):
    """Check a typed zip code. Returns (zip_code, message).

    zip_code is None when the box is blank (all of Manhattan) or the input is bad.
    message is None when nothing is wrong.
    """
    # Step 1: take off any spaces the user typed before or after
    zip_text = zip_text.strip()

    # Step 2: a blank box means "show me all of Manhattan", so nothing is wrong
    if zip_text == "":
        return None, None

    # Step 3: make sure it's a number. int() crashes on letters, so catch that
    try:
        zip_number = int(zip_text)
    except ValueError:
        return None, f'"{zip_text}" isn\'t a zip code. Use numbers only, like 10001.'

    # Step 4: zip codes are always 5 digits
    if len(zip_text) != 5:
        return None, f"Zip codes have 5 digits. You typed {len(zip_text)}."

    # Step 5: if the zip code is in our data, it's good to go
    if zip_text in known_zips:
        return zip_text, None

    # Step 6: it's not in our data, so find how far away every zip code is
    distances = []
    for known_zip in known_zips:
        distance = abs(int(known_zip) - zip_number)
        distances.append([distance, known_zip])

    # Step 7: sort so the smallest distance is first, then keep the first 3 zip codes
    distances.sort()
    closest = []
    for pair in distances[:3]:
        closest.append(pair[1])

    # Step 8: tell the user what went wrong and suggest the closest ones
    return None, (f"No coffee shops in the data for {zip_text}. Manhattan zip codes start "
                  f"with 100 or 101. Closest ones with shops: {', '.join(closest)}.")


# ---------------------------------------------------------------------------
# Favorites file (read + write)
# ---------------------------------------------------------------------------
#[FILE_IO] IDENTIFY & EXPLAIN
# These functions save the user's favorite shops to data/favorites.csv so they're
# still there the next time the app opens. load_favorites() READS the file into a
# list of dictionaries (one per shop). write_favorites() WRITES the whole list back.
# If the file doesn't exist yet, FileNotFoundError is caught and we start with [].
# Example: click "Save to favorites" on Bluestone Lane -> add_favorite() loads [],
# adds {"camis": "...", "name": "Bluestone Lane", "saved_clean_score": "91", ...},
# writes it -> the My favorites tab reads the file and shows that shop.
def load_favorites():
    """Read saved favorites from favorites.csv as a list of dictionaries."""
    favorites = []
    try:
        with open(FAVORITES_FILE, newline="", encoding="utf-8") as file:
            for row in csv.DictReader(file):
                if row.get("camis"):  # skip blank or broken rows
                    favorites.append(row)
    except FileNotFoundError:
        pass  # nobody has saved a favorite yet; that's fine
    return favorites


def write_favorites(favorites):
    """Write the whole list of favorites back to favorites.csv."""
    with open(FAVORITES_FILE, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=FAVORITE_FIELDS)
        writer.writeheader()
        writer.writerows(favorites)


def add_favorite(shop):
    """Save one shop (a row from the shops table). Returns False if already saved."""
    favorites = load_favorites()
    if str(shop["camis"]) in [fav["camis"] for fav in favorites]:
        return False
    favorites.append({
        "camis": str(shop["camis"]),
        "name": shop["name"],
        "address": shop["address"],
        "zip": shop["zip"],
        "saved_clean_score": f"{shop['clean_score']:.0f}",
        "saved_on": date.today().isoformat(),
    })
    write_favorites(favorites)
    return True


def remove_favorite(camis):
    favorites = [fav for fav in load_favorites() if fav["camis"] != str(camis)]
    write_favorites(favorites)


# ---------------------------------------------------------------------------
# Analysis helpers used on the "Compare chains" page
# ---------------------------------------------------------------------------
#[LOOP_VS_PANDAS] IDENTIFY & EXPLAIN
# Question: Which coffee chain has the highest average Clean Score?
# (only chains with at least min_locations scored locations count)

# Loop and dictionary version: go through every shop, add its score to that chain's
# total and add 1 to its count, then average = total / count for big enough chains.
# Example: Starbucks 90, Dunkin' 80, Starbucks 94 -> totals {"Starbucks": 184,
# "Dunkin'": 80}, counts {"Starbucks": 2, "Dunkin'": 1} -> with min 2 -> {"Starbucks": 92.0}
def chain_averages_with_loop(shops, min_locations):
    """Average Clean Score per chain using a plain loop and dictionaries."""
    totals = {}
    counts = {}
    for chain, score in zip(shops["chain"], shops["clean_score"]):
        totals[chain] = totals.get(chain, 0) + score
        counts[chain] = counts.get(chain, 0) + 1

    averages = {}
    for chain in totals:
        if counts[chain] >= min_locations:
            averages[chain] = totals[chain] / counts[chain]
    return averages


# Pandas version: groupby does the same thing in 3 lines (mean + count per chain,
# then keep chains with enough locations).
def chain_averages_with_pandas(shops, min_locations):
    """Same question as above, answered with groupby."""
    grouped = shops.groupby("chain")["clean_score"].agg(["mean", "count"])
    grouped = grouped[grouped["count"] >= min_locations]
    return grouped["mean"]


#[MANUAL_CALC] IDENTIFY & EXPLAIN
# My own loop to find the average, highest, and lowest Clean Score for one chain.
# total and count build up the average, and highest/lowest get replaced whenever
# a bigger or smaller score shows up. It's compared with .mean(), .max(), .min()
# in the "Double-check" table on the Compare chains page.
# Example: [90, 72, 95]
#   after 90: total 90,  count 1, highest 90, lowest 90
#   after 72: total 162, count 2, highest 90, lowest 72
#   after 95: total 257, count 3, highest 95, lowest 72  -> average 85.67
def score_summary_with_loop(scores):
    """Average, highest, and lowest Clean Score, calculated by hand."""
    total = 0
    count = 0
    highest = None
    lowest = None
    for score in scores:
        total += score
        count += 1
        if highest is None or score > highest:
            highest = score
        if lowest is None or score < lowest:
            lowest = score
    return total / count, highest, lowest


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------
def show_landing(violations, shops):
    """The opening page: three sections and a Start here button."""
    scored = shops.dropna(subset=["clean_score"])
    pct_a = (scored["grade"] == "A").mean()
    median_score = scored["clean_score"].median()
    latest = shops["inspection_date"].max()

    # ---- Hero ----
    show_html(f"""
        <p class="kicker">Manhattan &nbsp;·&nbsp; Coffee &amp; tea shops &nbsp;·&nbsp; NYC health inspections</p>
        <h1 class="hero">Know how clean the counter is<br>before it becomes your <em>regular</em>.</h1>
        <p class="lead">Clean Cup NYC turns New York City's health inspection records into a simple
        score you can check in a few seconds, for every one of Manhattan's {len(shops):,} coffee shops.</p>
    """)
    st.button("Start here  →", key="start_here", type="primary",
              on_click=go_to_page, args=("Find a clean spot",))
    show_html(f"""
        <div class="dateline">
          <span><b>{len(shops):,}</b> shops</span>
          <span><b>{pct_a:.0%}</b> graded A</span>
          <span><b>{median_score:.0f}</b> median Clean Score</span>
          <span>latest inspection <b>{latest:%b %d, %Y}</b></span>
        </div>
    """)

    # ---- 01: What it is and who it's for ----
    number_col, text_col = section_columns("01", "What it is")
    with text_col:
        left, right = st.columns(2, gap="large")
        left.markdown(
            "**A cleanliness check for coffee.** Every coffee shop in NYC gets surprise "
            "inspections. Inspectors write down every problem, from a dirty cloth to live roaches, "
            "and give penalty points. This app collects those inspections for Manhattan's coffee and "
            "tea shops and turns them into one easy number: the **Clean Score**."
        )
        right.markdown(
            "**Built for the Manhattan coffee regular.** If you live or work here, you probably have "
            "a go-to spot, or you're looking for one. Before a shop gets your money every morning, "
            "find out how it did on its last inspection. Anyone can use it, whether you're new to the "
            "city, visiting, or just curious about the place on your corner."
        )

    # ---- 02: Main features ----
    number_col, text_col = section_columns("02", "What you can do")
    with text_col:
        for feature in FEATURES:
            with st.container(key=f"feature_{feature['page'].replace(' ', '_')}"):
                name_col, words_col, button_col = st.columns([2, 6, 1], vertical_alignment="center")
                name_col.markdown(f"<p class='feat-name'>{feature['page']}</p>", unsafe_allow_html=True)
                words_col.markdown(f"<p class='feat-q'>“{feature['question']}”</p>"
                                   f"<p class='feat-how'>{feature['how']}</p>", unsafe_allow_html=True)
                button_col.button("Open →", key=f"open_{feature['page']}",
                                  on_click=go_to_page, args=(feature["page"],))

    # ---- 03: How to read a Clean Score ----
    number_col, text_col = section_columns("03", "Reading the score")
    with text_col:
        st.markdown(
            "NYC inspectors give **penalty points**, so a *lower* city score means cleaner. "
            "This app flips it so it reads like a test grade: **Clean Score = 100 − penalty points.** "
            "A shop with zero problems gets a perfect 100."
        )
        # A 0-100 scale drawn with plain HTML. Band widths match the real grade cutoffs.
        show_html(f"""
            <div class="scale">
              <div class="band band-c" style="width:73%"><span>C &nbsp;0–72</span></div>
              <div class="band band-b" style="width:14%"><span>B &nbsp;73–86</span></div>
              <div class="band band-a" style="width:13%"><span>A &nbsp;87–100</span></div>
              <div class="marker" style="left:{median_score:.0f}%"><span>Manhattan median: {median_score:.0f}</span></div>
            </div>
        """)
        chart_col, note_col = st.columns([3, 2], gap="large")
        grade_counts = scored["grade_label"].value_counts().reset_index()
        grade_counts.columns = ["Grade", "Shops"]
        stretch(chart_col.altair_chart,
            make_bar_chart(grade_counts, "Grade", "Shops",
                           title="Most Manhattan coffee shops have an A",
                           value_title="Number of coffee shops",
                           subtitle="Each shop's most recent inspection"),
        )
        note_col.markdown(
            "**Before you trust the numbers**\n\n"
            "- A score is from **one inspection**. A shop can have a bad day, or fix things the next morning.\n"
            "- Inspection dates differ. Always check *when* a shop was last inspected.\n"
            f"- {shops['clean_score'].isna().sum()} shops had paperwork-only inspections with no score, "
            "so they're left out of rankings.\n"
            "- Clean doesn't mean tasty. ☕"
        )
    st.caption("Data: NYC Department of Health and Mental Hygiene restaurant inspection results, "
               f"Coffee/Tea shops in Manhattan ({len(violations):,} violations).")


def show_finder(violations, shops):
    st.title("📍 Find a clean spot")
    st.write("**Question 1:** In my zip code, which coffee shops have a Clean Score of at least the number I choose?")

    known_zips = sorted(z for z in shops["zip"].unique() if z != "Unknown")

    left, right = st.columns([2, 1])
    with left:
        zip_text = st.text_input("Your zip code (leave blank for all of Manhattan)",
                                 placeholder="e.g. 10001")
        min_score = st.slider("Minimum Clean Score", 0, 100, 87,
                              help="87 or higher is an A. 100 means no problems at all.")
    with right:
        no_critical = st.checkbox("Only shops with zero critical violations")
        sort_label = st.selectbox("Sort results", list(SORT_OPTIONS.keys()))

    zip_code, problem = check_zip(zip_text, known_zips)
    if problem:
        st.error(problem)
        return

    # Filter with two (or three) conditions joined with AND.
    results = shops.dropna(subset=["clean_score"])
    if zip_code:
        results = results[results["zip"] == zip_code]
    area_name = f"zip code {zip_code}" if zip_code else "Manhattan"
    area_shops = results
    results = results[results["clean_score"] >= min_score]
    if no_critical:
        results = results[results["critical"] == 0]

    sort_column, smallest_first = SORT_OPTIONS[sort_label]
    results = results.sort_values([sort_column, "name"], ascending=[smallest_first, True])

    if results.empty:
        best = area_shops["clean_score"].max()
        st.warning(f"No coffee shops in {area_name} match these settings. "
                   f"The highest Clean Score there is {best:.0f}. Try lowering the slider"
                   + (" or unchecking 'zero critical violations'." if no_critical else "."))
        return

    share = len(results) / len(area_shops)
    st.success(f"**{len(results)}** of {len(area_shops)} coffee shops in {area_name} "
               f"({share:.0%}) have a Clean Score of {min_score} or higher.")

    # ---- Map ----
    on_map = results.dropna(subset=["latitude", "longitude"]).copy()
    missing = len(results) - len(on_map)
    on_map["color"] = on_map["grade"].map(lambda g: GRADE_INFO.get(g, GRADE_INFO["None"])["color"])
    on_map["clean"] = on_map["clean_score"].map(lambda s: f"{s:.0f}")
    on_map["inspected"] = on_map["inspection_date"].dt.strftime("%b %d, %Y").fillna("unknown")
    on_map["radius"] = 25 + on_map["critical"] * 12  # more critical problems = bigger dot
    map_data = on_map[["name", "address", "clean", "grade_label", "violations", "critical",
                       "inspected", "latitude", "longitude", "color", "radius"]]

    layer = pdk.Layer(
        "ScatterplotLayer",
        data=map_data,
        get_position="[longitude, latitude]",
        get_fill_color="color",
        get_radius="radius",
        radius_min_pixels=4,
        radius_max_pixels=18,
        pickable=True,
        opacity=0.85,
        stroked=True,
        get_line_color=[255, 255, 255],
        line_width_min_pixels=1,
    )
    view = pdk.ViewState(latitude=on_map["latitude"].mean(), longitude=on_map["longitude"].mean(),
                         zoom=14 if zip_code else 11.5, pitch=0)
    tooltip = {
        "html": "<b>{name}</b><br/>{address}<br/>Clean Score: <b>{clean}</b> &nbsp; Grade: {grade_label}"
                "<br/>Violations: {violations} ({critical} critical)<br/>Inspected: {inspected}",
        "style": {"backgroundColor": COFFEE_BROWN, "color": "white", "fontSize": "13px"},
    }
    st.pydeck_chart(pdk.Deck(layers=[layer], initial_view_state=view, tooltip=tooltip,
                             map_provider="carto", map_style="light"))
    legend = " &nbsp; ".join(
        f"<span style='color:rgb{tuple(GRADE_INFO[g]['color'])}'>●</span> {GRADE_INFO[g]['label']}"
        for g in ["A", "B", "C", "N", "Z"])
    st.markdown(f"<small>Dot color = grade &nbsp;|&nbsp; bigger dot = more critical violations "
                f"&nbsp;|&nbsp; {legend}</small>", unsafe_allow_html=True)
    if missing:
        st.caption(f"{missing} matching shop(s) have no map location and appear only in the table.")

    # ---- Table ----
    table = results[["name", "address", "zip", "clean_score", "grade_label", "violations",
                     "critical", "inspection_date"]].rename(columns={
        "name": "Shop", "address": "Address", "zip": "Zip", "clean_score": "Clean Score",
        "grade_label": "Grade", "violations": "Violations", "critical": "Critical",
        "inspection_date": "Last inspected"})
    stretch(st.dataframe, table, hide_index=True,
                 column_config={"Clean Score": st.column_config.ProgressColumn(
                     "Clean Score", min_value=0, max_value=100, format="%d"),
                     "Last inspected": st.column_config.DateColumn(format="MMM D, YYYY")})

    # ---- Save a favorite ----
    st.markdown("#### ⭐ Found a contender? Save it to your favorites")
    options = [f"{row.name} — {row.address} (Clean Score {row.clean_score:.0f})"
               for row in results.itertuples()]
    choice = st.selectbox("Pick a shop", options, key="fav_pick")
    if st.button("Save to favorites"):
        shop = results.iloc[options.index(choice)]
        if add_favorite(shop):
            st.success(f"Saved {shop['name']}! See it in the My favorites tab.")
        else:
            st.info(f"{shop['name']} is already in your favorites.")


def show_chains(violations, shops):
    st.title("🏷️ Compare chains")
    st.write("**Question 2:** Which coffee chains are the cleanest across their Manhattan locations, "
             "and how does the chain I pick compare?")

    scored = shops.dropna(subset=["clean_score"])

    col1, col2 = st.columns(2)
    with col1:
        metric_name = st.radio("Compare by", list(CHAIN_METRICS.keys()))
        min_locations = st.slider("Only chains with at least this many locations", 2, 20, 5)
    with col2:
        top_n = st.slider("How many chains to show", 3, 20, 10)
        search_text = st.text_input("Look up a chain (any capitalization)", placeholder="e.g. starbucks")

    metric = CHAIN_METRICS[metric_name]
    stats = (scored.groupby("chain")
             .agg(locations=("camis", "count"), value=(metric["column"], "mean"))
             .reset_index())
    stats = stats[stats["locations"] >= min_locations]
    stats = stats.sort_values("value", ascending=not metric["higher_is_better"])

    if stats.empty:
        st.warning(f"No chain has {min_locations}+ scored locations. Lower the slider.")
        return

    # ---- Check the typed chain name ----
    searched_chain = None
    # Clean what the user typed: squash spaces, ignore capitals and apostrophes
    # ("  GREGORYS " should still find "Gregory's Coffee").
    cleaned_search = " ".join(search_text.split()).lower().replace("'", "").replace("’", "")
    if cleaned_search:
        chain_keys = scored["chain"].str.lower().str.replace("'", "", regex=False)
        matches = scored[chain_keys.str.contains(cleaned_search, regex=False)]
        if matches.empty:
            all_chains = sorted(scored["chain"].unique())
            guesses = difflib.get_close_matches(cleaned_search, [c.lower() for c in all_chains], n=3, cutoff=0.6)
            hint = f" Did you mean: {', '.join(g.title() for g in guesses)}?" if guesses else ""
            st.warning(f'No chain matches "{search_text.strip()}".{hint}')
        else:
            searched_chain = matches["chain"].value_counts().index[0]  # most common match

    shown = stats.head(top_n)
    if searched_chain and searched_chain in stats["chain"].values and searched_chain not in shown["chain"].values:
        shown = pd.concat([shown, stats[stats["chain"] == searched_chain]])  # always show the searched chain

    direction = "higher is better" if metric["higher_is_better"] else "lower is better"
    stretch(st.altair_chart,
        make_bar_chart(shown, "chain", "value",
                       title=f"{metric_name} by chain",
                       value_title=f"{metric_name} ({metric['unit']})",
                       subtitle=f"Chains with {min_locations}+ scored Manhattan locations · {direction}",
                       value_format=metric["format"],
                       best_on_top="high" if metric["higher_is_better"] else "low",
                       highlight=searched_chain),
    )
    st.caption(metric["description"] + " A chain with few locations can swing a lot from one bad inspection.")

    # ---- Spotlight on the searched chain ----
    if searched_chain:
        chain_shops = scored[scored["chain"] == searched_chain]
        st.markdown(f"### Spotlight: {searched_chain} ({len(chain_shops)} scored locations)")

        my_avg, my_high, my_low = score_summary_with_loop(chain_shops["clean_score"])
        c1, c2, c3 = st.columns(3)
        c1.metric("Average Clean Score", f"{my_avg:.1f}")
        c2.metric("Best location", f"{my_high:.0f}")
        c3.metric("Worst location", f"{my_low:.0f}")

        # MANUAL_CALC check: compare my loop's answers with .mean(), .max(), .min()
        with st.expander("Double-check: my loop vs. Pandas"):
            check = pd.DataFrame({
                "Measure": ["Average", "Highest", "Lowest"],
                "My loop": [my_avg, my_high, my_low],
                "Pandas": [chain_shops["clean_score"].mean(), chain_shops["clean_score"].max(),
                           chain_shops["clean_score"].min()],
            })
            check["Match?"] = ["✅" if abs(a - b) < 1e-9 else "❌"
                               for a, b in zip(check["My loop"], check["Pandas"])]
            st.table(check)

        worst = chain_shops.sort_values("clean_score").head(3)[["name", "address", "clean_score", "critical"]]
        st.write("Locations with the lowest Clean Scores:")
        stretch(st.dataframe, worst.rename(columns={"name": "Shop", "address": "Address",
                                           "clean_score": "Clean Score", "critical": "Critical"}),
                     hide_index=True)
        if searched_chain not in stats["chain"].values:
            st.info(f"{searched_chain} has fewer than {min_locations} locations, so it isn't in the chart above.")

    # ---- Same question two ways ----
    with st.expander("Which chain has the highest average Clean Score? (answered two ways)"):
        # Confirm both give the same result: same chains, same averages, same winner.
        loop_result = chain_averages_with_loop(scored, min_locations)
        pandas_result = chain_averages_with_pandas(scored, min_locations)

        loop_best = max(loop_result, key=loop_result.get)
        pandas_best = pandas_result.idxmax()
        same_chains = set(loop_result.keys()) == set(pandas_result.index)
        same_values = all(abs(loop_result[c] - pandas_result[c]) < 1e-9 for c in pandas_result.index)

        st.write(f"**Loop + dictionary:** {loop_best} ({loop_result[loop_best]:.2f})")
        st.write(f"**Pandas groupby:** {pandas_best} ({pandas_result.max():.2f})")
        if same_chains and same_values and abs(loop_result[loop_best] - pandas_result.max()) < 1e-9:
            st.success(f"Both methods agree on all {len(pandas_result)} chain averages.")
        else:
            st.error("The two methods disagree. Something is wrong.")


def show_violations(violations, shops):
    st.title("🔎 What inspectors find")
    st.write("**Question 3:** In my neighborhood, what kinds of problems do inspectors find most often, "
             "and how many are critical?")

    counts = violations["neighborhood"].value_counts()
    # Only list neighborhoods with enough violations to say something meaningful.
    options = ["All of Manhattan"] + [f"{name} ({count} violations)"
                                      for name, count in counts.items() if count >= 10]
    col1, col2 = st.columns([2, 1])
    with col1:
        choice = st.selectbox("Neighborhood", options)
    with col2:
        critical_only = st.toggle("Critical violations only")

    if choice == "All of Manhattan":
        area = violations
        area_name = "Manhattan"
    else:
        area_name = choice.rsplit(" (", 1)[0]
        area = violations[violations["neighborhood"] == area_name]

    if critical_only:
        area = area[area["is_critical"]]
    if area.empty:
        st.warning(f"No {'critical ' if critical_only else ''}violations recorded in {area_name}. Good news!")
        return

    area_shop_ids = area["camis"].unique()
    area_shops = shops[shops["neighborhood"] == area_name] if area_name != "Manhattan" else shops
    pct_critical = area["is_critical"].mean() if not critical_only else 1.0
    pest_shops = area[area["category"] == PEST_CATEGORY]["camis"].nunique()

    c1, c2, c3 = st.columns(3)
    c1.metric("Violations", f"{len(area):,}")
    c2.metric("Critical", f"{pct_critical:.0%}")
    c3.metric("Shops where pests were seen", f"{pest_shops} of {len(area_shops)}")

    category_counts = area["category"].value_counts().reset_index()
    category_counts.columns = ["Category", "Violations"]
    stretch(st.altair_chart,
        make_bar_chart(category_counts, "Category", "Violations",
                       title=f"Most common problems in {area_name}",
                       value_title="Number of violations",
                       subtitle=f"{'Critical violations only · ' if critical_only else ''}"
                                f"{len(area_shop_ids)} shops with at least one violation",
                       color=LATTE if not critical_only else HIGHLIGHT_RED,
                       highlight=PEST_CATEGORY),
    )

    st.markdown("#### Critical vs. not critical, by category")
    flagged = area[area["critical_flag"].isin(["Critical", "Not Critical"])]
    pivot = pd.pivot_table(flagged, index="category", columns="critical_flag", values="camis",
                           aggfunc="count", fill_value=0)
    pivot.index.name = "Category"
    pivot.columns.name = None
    pivot["Total"] = pivot.sum(axis=1)
    pivot = pivot.sort_values("Total", ascending=False)
    stretch(st.dataframe, pivot)

    st.markdown("#### The 5 most common specific violations")
    top_five = (area.groupby(["violation_code", "violation_description"])
                .size().reset_index(name="Times cited")
                .sort_values("Times cited", ascending=False).head(5))
    top_five["violation_description"] = top_five["violation_description"].str.slice(0, 120) + "…"
    stretch(st.dataframe, top_five.rename(columns={"violation_code": "Code", "violation_description": "Description"}),
                 hide_index=True)
    st.caption("A 'critical' violation is one NYC says is most likely to cause foodborne illness. "
               "One violation can be a quick fix. Look for patterns, not single citations.")


def show_favorites(violations, shops):
    st.title("⭐ My favorites")
    st.write("Shops you saved from the map. Saved to `data/favorites.csv`, so they're still here next time.")

    favorites = load_favorites()
    if not favorites:
        st.info("No favorites yet. Go to the Find a clean spot tab and save a shop.")
        return

    current = shops.set_index(shops["camis"].astype(str))
    total_score = 0
    scored_count = 0
    for fav in favorites:
        with st.container(border=True):
            left, right = st.columns([4, 1])
            left.markdown(f"**{fav['name']}**  \n{fav['address']}, {fav['zip']}  \n"
                          f"<small>Saved {fav['saved_on']}</small>", unsafe_allow_html=True)

            if fav["camis"] not in current.index:
                left.warning("This shop isn't in the current data anymore.")
            else:
                now = current.loc[fav["camis"], "clean_score"]
                try:
                    saved = float(fav["saved_clean_score"])
                except ValueError:
                    saved = None
                if pd.notna(now):
                    total_score += now
                    scored_count += 1
                    change = None if saved is None else now - saved
                    right.metric("Clean Score", f"{now:.0f}",
                                 delta=None if not change else f"{change:+.0f} since saved")

            if right.button("Remove", key=f"remove_{fav['camis']}"):
                remove_favorite(fav["camis"])
                st.rerun()

    if scored_count:
        st.write(f"Your {scored_count} favorite(s) average a Clean Score of **{total_score / scored_count:.1f}**.")


# Menu along the top: tab name -> page function. The order here is the order of the tabs.
PAGES = {
    "Home": show_landing,
    "Find a clean spot": show_finder,
    "Compare chains": show_chains,
    "What inspectors find": show_violations,
    "My favorites": show_favorites,
}


def go_to_page(page_name):
    """Used by buttons: switch the top menu to another page."""
    st.session_state["page"] = page_name


def main():
    st.set_page_config(page_title="Clean Cup NYC", page_icon="☕", layout="wide",
                       initial_sidebar_state="collapsed")
    add_styles()
    violations, shops = load_data()

    if "page" not in st.session_state:
        st.session_state["page"] = "Home"

    # Top bar: animated cup logo on the left, page menu on the right.
    logo_col, menu_col = st.columns([1.3, 4], vertical_alignment="center")
    with logo_col:
        show_html(LOGO_HTML)
    with menu_col:
        with st.container(key="topnav"):
            st.radio("Go to", list(PAGES.keys()), key="page", horizontal=True,
                     label_visibility="collapsed")
    show_html("<hr class='topline'>")

    PAGES[st.session_state["page"]](violations, shops)


main()
