"""news_region.py — the region a headline is about, read in its own words (24 Dec 2026).
Before, a headline took the region of its newspaper: a Dutch court order printed in Hong Kong was « Asia ».

Rule: the places named in the title decide; without any, those of the summary; without any, the country a national paper
writes for (HOME), else World. A headline about two regions is in both, and in World. Fixed word lists, no guess by a model."""
import html
import re

from config import RSS_SOURCES

# (region, place, its point on the map of templates/partials/_news_map.html, the words that name it). « ELSE » = outside the three regions:
# such a headline belongs to World. Capitals count (« US » is not « us »). Companies: those whose name is often the subject of the news.
PLACES = [
    ("USA", "United States", (269, 117),
     r"US(?!\$)|U\.S\.|USA|United States|America|Americans?|Washington|White House|Congress|Senate|Senators?|House Republicans|Democrats?|Democratic Party|"
     r"Republicans?|GOP|Trump|Vance|Pentagon|Medicare|Medicaid|Social Security|IRS|401\(k\)s?|529 plans?|FDA|FTC|SEC|Fed|Federal Reserve|FOMC|Treasury|"
     r"Treasuries|Wall Street|S&P(?: 500)?|Nasdaq|Dow(?: Jones)?|Russell 2000|NYSE|New York|New Jersey|Manhattan|California|Californian|Los Angeles|"
     r"San Francisco|Silicon Valley|Hollywood|Texas|Texan|Houston|Dallas|Florida|Miami|Chicago|Illinois|Boston|Massachusetts|Philadelphia|Pennsylvania|"
     r"Seattle|Atlanta|Detroit|Michigan|Ohio|Alaska|Hawaii|Las Vegas|Nevada|Arizona|Colorado|Denver|West Virginia|Carolina|Northeastern US|East Coast|"
     r"West Coast|Midwest|Nvidia|Apple|Microsoft|Alphabet|Google|Amazon|Meta|Tesla|SpaceX|OpenAI|Anthropic|Intel|AMD|Micron|Broadcom|Oracle|Palantir|Netflix|"
     r"Boeing|Lockheed|Caterpillar|Deere|Walmart|Costco|Starbucks|McDonald['’]s|Nike|Coca-Cola|PepsiCo|Disney|Ford|General Motors|GM|JPMorgan|"
     r"Goldman(?: Sachs)?|Morgan Stanley|Citigroup|Citi|Wells Fargo|Bank of America|BlackRock|Blackstone|Berkshire|Buffett|Exxon(?:Mobil)?|Chevron|Pfizer|"
     r"Moderna|Merck|Eli Lilly|UnitedHealth|Intuitive|GE Vernova|Elon Musk|Musk"),
    ("EU", "United Kingdom", (477, 80),
     r"UK|U\.K\.|Britain|British|Briton|Britons|England|English|Scotland|Scottish|Wales|London|FTSE(?: 100)?|Bank of England|BoE|Downing Street|HMRC|NHS|"
     r"[Gg]ilts?|Reform UK|Labour|Imperial Brands|Westminster|LME|BP|Shell|HSBC|Barclays|Lloyds|AstraZeneca|GSK|Unilever|Diageo|Rolls-Royce|Vodafone|Tesco"),
    ("EU", "Germany", (501, 85),
     r"Germany|German|Germans|Berlin|Frankfurt|Munich|DAX|Bundesbank|Bund|Bunds|Volkswagen|VW|BMW|Mercedes(?:-Benz)?|Porsche|Siemens|SAP|Deutsche Bank|"
     r"Commerzbank|Bayer|BASF|Rheinmetall|Adidas|Allianz"),
    ("EU", "France", (485, 96),
     r"France|French|Paris|CAC 40|Macron|LVMH|Herm[eè]s|Kering|L['’]Or[eé]al|TotalEnergies|BNP(?: Paribas)?|Soci[eé]t[eé] G[eé]n[eé]rale|Airbus|Renault|"
     r"Stellantis|Sanofi|Safran|Monaco"),
    ("EU", "Italy", (507, 107),
     r"Italy|Italian|Italians|Rome|Milan|Ferrari|Leonardo|UniCredit|Eni|Enel"),
    ("EU", "Spain", (472, 113),
     r"Spain|Spanish|Madrid|Barcelona|Santander|BBVA|Inditex|Portugal|Portuguese|Lisbon"),
    ("EU", "Netherlands", (491, 81),
     r"Netherlands|Dutch|Amsterdam|The Hague|ASML|Philips|ING|Ahold|Belgium|Belgian|Luxembourg"),
    ("EU", "Switzerland", (497, 96),
     r"Switzerland|Swiss|Zurich|Geneva|Davos|SNB|Swiss National Bank|Nestl[eé]|Novartis|Roche|UBS|Glencore|Geberit|Mercuria|Trafigura"),
    ("EU", "Nordic countries", (508, 57),
     r"Sweden|Swedish|Stockholm|Norway|Norwegian|Oslo|Denmark|Danish|Copenhagen|Greenland|Finland|Finnish|Helsinki|Iceland|Novo Nordisk|Maersk|Ericsson|"
     r"Nokia|Spotify|Volvo|Ikea|IKEA"),
    ("EU", "Ukraine", (544, 90),
     r"Ukraine|Ukrainian|Kyiv|Zelensky(?:y|iy)?"),
    ("EU", "Russia", (555, 72),
     r"Russia|Russian|Russians|Moscow|Kremlin|Putin"),
    ("EU", "Poland", (519, 82),
     r"Poland|Polish|Warsaw"),
    ("EU", "Greece", (527, 115),
     r"Greece|Greek|Athens"),
    ("EU", "Ireland", (464, 79),
     r"Ireland|Irish|Dublin"),
    ("EU", "Europe", None,
     r"Europe|European|Europeans|EU|E\.U\.|euro[ -]?(?:zone|area)|Eurozone|Brussels|ECB|European Central Bank|Lagarde|Stoxx(?: 600)?|Euronext|Austria|"
     r"Austrian|Vienna|Czech|Prague|Hungary|Hungarian|Budapest|Romania|Romanian|Bulgaria|Croatia|Serbia|Slovakia|Slovenia|Estonia|Latvia|Lithuania|Baltic|"
     r"Nato|NATO"),
    ("ASIE", "China", (708, 126),
     r"China|Chinese|Beijing|Shanghai|Shenzhen|Guangzhou|Guangdong|Xi Jinping|Xi|PLA|PBOC|Politburo|yuan|renminbi|CSI 300|Alibaba|Baidu|ByteDance|TikTok|"
     r"Huawei|Xiaomi|BYD|CATL|JD\.com|PDD|Temu|Shein|DeepSeek|Unitree|SMIC|Ant Group|Tencent|Geely"),
    ("ASIE", "Hong Kong", (740, 162),
     r"Hong Kong|Hongkongers?|HK\$|Hang Seng|HKEX|HKMA|Macau"),
    ("ASIE", "Taiwan", (754, 158),
     r"Taiwan|Taiwanese|Taipei|TSMC|Foxconn|MediaTek"),
    ("ASIE", "Japan", (782, 123),
     r"Japan|Japanese|Tokyo|Osaka|Sapporo|Kyoto|Nikkei(?: 225)?|Topix|BOJ|BoJ|Bank of Japan|Takaichi|Ueda|JGBs?|Renesas|Toyota|Honda|Nissan|Sony|SoftBank|"
     r"Nintendo|Fanuc|Mitsubishi|MUFG|Mitsui|Nomura|Seven & i"),
    ("ASIE", "Korea", (759, 123),
     r"Korea|Korean|Koreans|Seoul|Pyongyang|Kospi|BOK|Samsung|SK Hynix|SK Group|Hyundai|LG|Kia"),
    ("ASIE", "India", (660, 163),
     r"India|Indian|Indians|Mumbai|Delhi|Bengaluru|Modi|rupees?|Sensex|Nifty|Reliance|Adani|Tata|Infosys"),
    ("ASIE", "Pakistan and Bangladesh", (636, 141),
     r"Pakistan|Pakistani|Bangladesh|Bangladeshi|Sri Lanka|Nepal"),
    ("ASIE", "Southeast Asia", (719, 200),
     r"Singapore|Singaporean|Malaysia|Malaysian|Kuala Lumpur|Indonesia|Indonesian|Jakarta|Thailand|Thai|Bangkok|Vietnam|Vietnamese|Hanoi|Philippines|"
     r"Philippine|Filipinos?|Manila|Myanmar|Cambodia|Cambodian|Laos|South China Sea|Asean|ASEAN"),
    ("ASIE", "Central Asia", (622, 98),
     r"Kazakhstan|Kazatomprom|Uzbekistan|Mongolia"),
    ("ASIE", "Asia", None,
     r"Asia|Asian|Asians|Asia-Pacific"),
    ("ELSE", "Iran and the Gulf", (599, 144),
     r"Iran|Iranian|Tehran|Iraq|Iraqi|Saudi|Riyadh|Aramco|Qatar|Dubai|Abu Dhabi|UAE|Emirates|Kuwait|Oman|Yemen|Houthis?|Hormuz|Red Sea|Middle East|OPEC\+?|"
     r"Opec\+?"),
    ("ELSE", "Israel and its neighbours", (559, 134),
     r"Israel|Israeli|Gaza|Hamas|Hezbollah|Lebanon|Syria"),
    ("ELSE", "Turkey", (551, 117),
     r"Turkey|Turkish|T[uü]rkiye|Istanbul"),
    ("ELSE", "Africa", (527, 217),
     r"Egypt|Egyptian|Africa|African|Nigeria|Nigerian|Kenya|Ethiopia|Ghana|Congo|Sudan|Morocco|Algeria|Libya|Zambia"),
    ("ELSE", "Latin America", (342, 262),
     r"Latin America|Brazil|Brazilian|Argentina|Milei|Chile|Chilean|Peru|Colombia|Colombian|Venezuela|Venezuelan|Maduro|Uruguay|Ecuador|Bolivia|Panama|"
     r"Caribbean|Cuba|Cuban"),
    ("ELSE", "Mexico", (249, 159),
     r"Mexico|Mexican"),
    ("ELSE", "Canada", (276, 72),
     r"Canada|Canadian|Canadians|Ottawa|Toronto"),
    ("ELSE", "Australia", (783, 290),
     r"Australia|Australian|Sydney|Melbourne|RBA|New Zealand"),
    ("ELSE", "Emerging markets", None,
     r"[Ee]merging[ -]market|EM"),
]
REGIONS = ("USA", "EU", "ASIE")
HOME = {s["name"]: s["region"] for s in RSS_SOURCES.values() if s.get("home")}      # papers written for one country: their headlines that name no place are about it
_FIND = [(region, place, re.compile(r"(?<![\w$])(?:" + words + r")(?!\w)")) for region, place, _, words in PLACES]


def _named(text: str) -> list[tuple[str, str, list[str]]]:
    text = re.sub(r"<[^>]+>|https?://\S+", " ", html.unescape(text or ""))
    text = re.sub(r"£(?=\d)", " UK ", text)
    text = re.sub(r"\bSouth China Morning Post\b|\bWall Street Journal\b|\bUS\$", " ", text)
    return [(region, place, list(dict.fromkeys(rx.findall(text)))) for region, place, rx in _FIND if rx.search(text)]


def read(title: str, summary: str = "", source: str = "") -> dict:
    """regions: the tabs the headline belongs to (« GLOBAL » = World: two regions, a place outside the three, or no place at all);
    places: the places it names; sorted_by: the words that decided."""
    found = _named(title) or _named(summary)
    areas = {r for r, _, _ in found}
    mine = [r for r in REGIONS if r in areas] or ([HOME[source]] if not found and source in HOME else [])
    return {"regions": (["GLOBAL"] if len(areas) > 1 or not mine else []) + mine, "places": [p for _, p, _ in found],
            "sorted_by": [w for _, _, words in found for w in words]}
