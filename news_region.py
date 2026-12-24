"""news_region.py — the region a headline is about, read in its own words (24 Dec 2026).
Before, a headline took the region of its newspaper: a Dutch court order printed in Hong Kong was « Asia ».

Rule: the places named in the title decide; without any, those of the summary; without any, the country a national paper
writes for (HOME), else World. A headline about two regions is in both, and in World. Fixed word lists, no guess by a model."""
import html
import re

# Words that name one region only. Capitals count (« US » is not « us »). Companies: only those whose name is the subject of the news.
WORDS = {
    "USA": r"""US(?!\$)|U\.S\.|USA|United States|America|Americans?|Washington|White House|Congress|Senate|Senators?|House Republicans|
        Democrats?|Democratic Party|Republicans?|GOP|Trump|Vance|Pentagon|Medicare|Medicaid|Social Security|IRS|401\(k\)s?|529 plans?|FDA|FTC|SEC|
        Fed|Federal Reserve|FOMC|Treasury|Treasuries|Wall Street|S&P(?: 500)?|Nasdaq|Dow(?: Jones)?|Russell 2000|NYSE|New York|New Jersey|Manhattan|
        California|Californian|Los Angeles|San Francisco|Silicon Valley|Hollywood|Texas|Texan|Houston|Dallas|Florida|Miami|Chicago|Illinois|Boston|Massachusetts|Philadelphia|Pennsylvania|
        Seattle|Atlanta|Detroit|Michigan|Ohio|Alaska|Hawaii|Las Vegas|Nevada|Arizona|Colorado|Denver|West Virginia|Carolina|Northeastern US|East Coast|West Coast|Midwest|
        Nvidia|Apple|Microsoft|Alphabet|Google|Amazon|Meta|Tesla|SpaceX|OpenAI|Anthropic|Intel|AMD|Micron|Broadcom|Oracle|Palantir|Netflix|Boeing|Lockheed|Caterpillar|Deere|
        Walmart|Costco|Starbucks|McDonald['’]s|Nike|Coca-Cola|PepsiCo|Disney|Ford|General Motors|GM|JPMorgan|Goldman(?: Sachs)?|Morgan Stanley|Citigroup|Citi|Wells Fargo|
        Bank of America|BlackRock|Blackstone|Berkshire|Buffett|Exxon(?:Mobil)?|Chevron|Pfizer|Moderna|Merck|Eli Lilly|UnitedHealth|Intuitive|GE Vernova|Elon Musk|Musk""",
    "EU": r"""Europe|European|Europeans|EU|E\.U\.|euro[ -]?(?:zone|area)|Eurozone|Brussels|ECB|European Central Bank|Lagarde|Stoxx(?: 600)?|Euronext|
        UK|U\.K\.|Britain|British|Briton|Britons|England|English|Scotland|Scottish|Wales|London|FTSE(?: 100)?|Bank of England|BoE|Downing Street|HMRC|NHS|[Gg]ilts?|Reform UK|Labour|Imperial Brands|Westminster|
        Germany|German|Germans|Berlin|Frankfurt|Munich|DAX|Bundesbank|Bund|Bunds|France|French|Paris|CAC 40|Macron|Italy|Italian|Italians|Rome|Milan|Spain|Spanish|Madrid|Barcelona|Portugal|Portuguese|Lisbon|
        Netherlands|Dutch|Amsterdam|The Hague|Belgium|Belgian|Luxembourg|Switzerland|Swiss|Zurich|Geneva|Davos|SNB|Swiss National Bank|Austria|Austrian|Vienna|Ireland|Irish|Dublin|
        Sweden|Swedish|Stockholm|Norway|Norwegian|Oslo|Denmark|Danish|Copenhagen|Greenland|Finland|Finnish|Helsinki|Iceland|Poland|Polish|Warsaw|Czech|Prague|Hungary|Hungarian|Budapest|Romania|Romanian|Bulgaria|
        Greece|Greek|Athens|Croatia|Serbia|Slovakia|Slovenia|Estonia|Latvia|Lithuania|Baltic|Ukraine|Ukrainian|Kyiv|Zelensky(?:y|iy)?|Russia|Russian|Russians|Moscow|Kremlin|Putin|Nato|NATO|LME|Monaco|
        BP|Shell|HSBC|Barclays|Lloyds|AstraZeneca|GSK|Unilever|Diageo|Rolls-Royce|Vodafone|Tesco|LVMH|Herm[eè]s|Kering|L['’]Or[eé]al|TotalEnergies|BNP(?: Paribas)?|Soci[eé]t[eé] G[eé]n[eé]rale|Airbus|Renault|Stellantis|Sanofi|Safran|
        Volkswagen|VW|BMW|Mercedes(?:-Benz)?|Porsche|Siemens|SAP|Deutsche Bank|Commerzbank|Bayer|BASF|Rheinmetall|Adidas|Allianz|Ferrari|Leonardo|UniCredit|Eni|Enel|ASML|Philips|ING|Ahold|
        Nestl[eé]|Novartis|Roche|UBS|Glencore|Geberit|Mercuria|Trafigura|Novo Nordisk|Maersk|Ericsson|Nokia|Spotify|Volvo|Ikea|IKEA|Santander|BBVA|Inditex""",
    "ASIE": r"""Asia|Asian|Asians|Asia-Pacific|China|Chinese|Beijing|Shanghai|Shenzhen|Guangzhou|Guangdong|Xi Jinping|Xi|PLA|PBOC|Politburo|yuan|renminbi|CSI 300|
        Hong Kong|Hongkongers?|HK\$|Hang Seng|HKEX|HKMA|Macau|Taiwan|Taiwanese|Taipei|TSMC|Foxconn|MediaTek|Japan|Japanese|Tokyo|Osaka|Sapporo|Kyoto|Nikkei(?: 225)?|Topix|BOJ|BoJ|Bank of Japan|Takaichi|Ueda|JGBs?|BOK|Renesas|Geely|Hashkey|
        Korea|Korean|Koreans|Seoul|Pyongyang|Kospi|India|Indian(?!a)|Indians|Mumbai|Delhi|Bengaluru|Modi|rupees?|Sensex|Nifty|Pakistan|Pakistani|Bangladesh|Bangladeshi|Sri Lanka|Nepal|
        Singapore|Singaporean|Malaysia|Malaysian|Kuala Lumpur|Indonesia|Indonesian|Jakarta|Thailand|Thai|Bangkok|Vietnam|Vietnamese|Hanoi|Philippines?|Philippine|Filipinos?|Manila|Myanmar|Cambodia|Cambodian|Laos|Mongolia|
        South China Sea|Asean|ASEAN|Kazakhstan|Kazatomprom|Uzbekistan|Samsung|SK Hynix|SK Group|Hyundai|LG|Kia|Toyota|Honda|Nissan|Sony|SoftBank|Nintendo|Fanuc|Mitsubishi|MUFG|Mitsui|Nomura|Seven & i|
        Alibaba|Tencent|Baidu|ByteDance|TikTok|Huawei|Xiaomi|BYD|CATL|JD\.com|PDD|Temu|Shein|DeepSeek|Unitree|SMIC|Ant Group|Reliance|Adani|Tata|Infosys""",
    # Outside the three: such a headline belongs to World.
    "ELSE": r"""Middle East|Iran|Iranian|Tehran|Israel|Israeli|Gaza|Hamas|Hezbollah|Lebanon|Syria|Iraq|Iraqi|Saudi|Riyadh|Aramco|Qatar|Dubai|Abu Dhabi|UAE|Emirates|Kuwait|Oman|Yemen|Houthis?|Hormuz|Red Sea|Turkey|Turkish|T[uü]rkiye|Istanbul|
        Egypt|Egyptian|Africa|African|Nigeria|Nigerian|Kenya|Ethiopia|Ghana|Congo|Sudan|Morocco|Algeria|Libya|Zambia|Latin America|Mexico|Mexican|Brazil|Brazilian|Argentina|Milei|Chile|Chilean|Peru|Colombia|Colombian|Venezuela|Uruguay|Ecuador|Bolivia|Venezuelan|Maduro|Cuba|Cuban|Panama|Caribbean|
        Canada|Canadian|Ottawa|Toronto|Australia|Australian|Sydney|Melbourne|RBA|New Zealand|OPEC\+?|Opec\+?|emerging[ -]market|EM""",
}
REGIONS = ("USA", "EU", "ASIE")
HOME = {"CNBC": "USA", "MarketWatch": "USA", "BBC": "EU"}      # papers written for one country: their headlines that name no place are about it
_FIND = {k: re.compile(r"(?<![\w$])(?:" + re.sub(r"\n\s*", "", v) + r")(?!\w)") for k, v in WORDS.items()}


def _named(text: str) -> dict[str, list[str]]:
    text = re.sub(r"<[^>]+>|https?://\S+", " ", html.unescape(text or "")).replace("Emerging", "emerging")
    text = re.sub(r"£(?=\d)", " UK ", text)
    text = re.sub(r"\bSouth China Morning Post\b|\bWall Street Journal\b|\bUS\$", " ", text)
    return {k: list(dict.fromkeys(rx.findall(text))) for k, rx in _FIND.items() if rx.search(text)}


def regions_of(title: str, summary: str = "", source: str = "") -> tuple[list[str], list[str]]:
    """(tabs the headline belongs to, the words that decided). « GLOBAL » = World: two regions, a place outside the three, or no place at all."""
    found = _named(title) or _named(summary)
    words = [w for k in found for w in found[k]]
    if not found:
        return ([HOME[source]] if source in HOME else ["GLOBAL"]), words
    mine = [r for r in REGIONS if r in found]
    return (["GLOBAL"] if len(found) > 1 or not mine else []) + mine, words
