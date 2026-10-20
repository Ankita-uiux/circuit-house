"""
Turns the electronics product dataset (CSV: name, main_category, sub_category,
image, link, ratings, no_of_ratings, discount_price, actual_price) into the
store catalog: artifacts/api-server/src/data/catalog-dataset.json.

What it does:
- sorts each row into a store category by its name (the CSV has one category);
- keeps main products (phones, laptops, tablets, audio, watches, TVs, cameras,
  game controllers) and useful accessories (chargers, cables, mice, keyboards,
  power banks, laptop bags); drops cases, screen protectors, refurbished
  ("Renewed") items and non-electronics;
- merges colour variants of the same model into one product with colours;
- reads price, list price (MRP), rating and review count as given in the data;
- pulls key specs (RAM, storage, processor, display, battery, ...) from the name.

Usage: python3 scripts/import-product-dataset.py path/to/electronics_product.csv
"""

import csv
import hashlib
import json
import math
import re
import sys
from collections import OrderedDict
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "artifacts/api-server/src/data/catalog-dataset.json"

BRANDS = {
    "apple": "Apple", "samsung": "Samsung", "oneplus": "OnePlus", "redmi": "Redmi", "xiaomi": "Xiaomi", "mi": "Xiaomi",
    "realme": "realme", "oppo": "OPPO", "vivo": "Vivo", "iqoo": "iQOO", "motorola": "Motorola", "poco": "POCO",
    "nokia": "Nokia", "nothing": "Nothing", "google": "Google", "tecno": "Tecno", "infinix": "Infinix", "lava": "Lava",
    "hp": "HP", "dell": "Dell", "lenovo": "Lenovo", "asus": "ASUS", "acer": "Acer", "msi": "MSI", "microsoft": "Microsoft",
    "boat": "boAt", "jbl": "JBL", "sony": "Sony", "noise": "Noise", "fire-boltt": "Fire-Boltt", "amazfit": "Amazfit",
    "boult": "Boult", "zebronics": "Zebronics", "portronics": "Portronics", "ambrane": "Ambrane", "logitech": "Logitech",
    "canon": "Canon", "nikon": "Nikon", "fujifilm": "Fujifilm", "gopro": "GoPro", "lg": "LG", "tcl": "TCL",
    "hisense": "Hisense", "sansui": "Sansui", "toshiba": "Toshiba", "skyworth": "Skyworth", "vu": "Vu", "kodak": "Kodak",
    "pebble": "Pebble", "fastrack": "Fastrack", "titan": "Titan", "garmin": "Garmin", "huawei": "Huawei", "honor": "Honor",
    "sennheiser": "Sennheiser", "skullcandy": "Skullcandy", "marshall": "Marshall", "bose": "Bose", "mivi": "Mivi",
    "ptron": "pTron", "truke": "Truke", "redgear": "Redgear", "cosmic": "Cosmic Byte", "evofox": "EvoFox",
    "anker": "Anker", "belkin": "Belkin", "urbn": "URBN", "mi-xiaomi": "Xiaomi", "dizo": "DIZO", "crossbeats": "CrossBeats",
    "gizmore": "Gizmore", "beatxp": "beatXP", "hammer": "Hammer", "wings": "Wings", "philips": "Philips",
    "american": "American Tourister", "wildcraft": "Wildcraft", "skybags": "Skybags", "targus": "Targus",
    "sandisk": "SanDisk", "hp,": "HP", "tp-link": "TP-Link", "intex": "Intex", "acwo": "ACwO", "stuffcool": "Stuffcool",
    "syska": "Syska", "duracell": "Duracell", "spigen": "Spigen", "jabra": "Jabra", "audio-technica": "Audio-Technica",
}

COLOUR = re.compile(r"\b(black|white|blue|green|red|pink|purple|violet|grey|gray|silver|gold|golden|yellow|orange|"
                    r"brown|beige|cream|teal|aqua|navy|bronze|copper|graphite|midnight|starlight|lavender|mint|"
                    r"titanium|olive|ivory|charcoal|ash|rose|coral|sky|ocean|forest|jet|carbon|cyan|sea|space)\b", re.I)

NOT_ELECTRONIC = re.compile(r"\b(fan|punch|bookmark|wrap|table|desk organi[sz]er|sticker|magnet|stationery|notebook paper|"
                            r"diary|pen\b(?! drive)|pencil|cajon|guitar|ukulele|drum|keyboard piano|flute|tape|glue|"
                            r"lamp|bulb|torch|led strip|extension board|plug|iron|kettle|trimmer|shaver|hair|toy|"
                            r"umbrella|bottle|wallet|frame|clock|calculator|battery aa|batteries|alkaline)\b", re.I)
PHONE_ACCESSORY = re.compile(r"\b(case|cover|tempered|glass|screen protector|protector|skin|lens protector|holder|stand|"
                             r"mount|grip|ring|strap|band for|bands for|replacement|cleaning|pouch|sleeve|charging dock|"
                             r"compatible with|compatible for|for iphone|for samsung|for oneplus|for redmi|for apple|for galaxy|"
                             r"stylus|ear tips|cushion|ear ?pads|silicone|film|charger for|cable for|adapter for|dock)\b", re.I)


def money(value):
    digits = re.sub(r"[^\d.]", "", value or "")
    try:
        number = float(digits)
    except ValueError:
        return None
    return int(round(number)) if number > 0 else None


def rating_of(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if 1 <= number <= 5 else None


def reviews_of(value):
    digits = re.sub(r"[^\d]", "", value or "")
    return int(digits) if digits else None


# Words that mean "an accessory for a product", never the product itself.
MAIN_JUNK = re.compile(r"\b(case|cases|cover|covers|protector|protection|tempered|glass|guard|skin|skins|cloth|cleaning|"
                       r"table|stand|holder|mount|mounts|bracket|car speaker|car audio|coaxial|tips|replacement|strap|straps|sleeve|bag|kickstand|remote|pencil|"
                       r"stylus|selfie stick|keyboard case|film|decal|sticker|hard disk|hard drive|ethernet|hub|cable|charger|"
                       r"charging dock|adapter|converter|organi[sz]er|wifi camera|wi-fi camera|security|surveillance|"
                       r"cctv|baby monitor|pan/tilt|ip camera|motion camera|dash ?cam|spy)\b", re.I)


def category_of(name):
    s = name.lower()
    if not re.match(r"^[a-z0-9(]", s):
        return None
    if s.startswith("(renewed)") or "refurbished" in s or "renewed" in s:
        return None
    if re.search(r"\b(landline|cordless phone|feature phone|keypad)\b", s):
        return None
    if re.match(r"^(amazon|amazonbasics|amazon basics|solimo)\b", s):
        return None
    accessory = bool(PHONE_ACCESSORY.search(s)) or bool(MAIN_JUNK.search(s))
    main = category_main(s, accessory)
    if main:
        return main
    if NOT_ELECTRONIC.search(s):
        return None
    return accessory_category(s)


def category_main(s, accessory):
    if accessory:
        # Only audio gear may mention "cable"/"adapter" etc. (e.g. "wired earphones with cable").
        if re.search(r"\b(earbuds|earphones?|headphones?|neckband|speaker|soundbar|tws)\b", s) and not re.search(r"\b(case|cover|holder|stand|strap|tips|replacement|cushion|pads|remote|protector|skin|sticker|adapter for|splitter|organi[sz]er|cleaner|cleaning|brush|kit|hook|hanger|ear ?pads)\b", s):
            return "Audio"
        return None
    # Phones: RAM/storage in the name, a phone brand at the start, not an accessory for one.
    if not accessory and re.search(r"\b\d+ ?gb (ram|rom|storage)\b|\(\d+ ?gb, \d+ ?gb", s) \
            and re.search(r"^(apple iphone|samsung galaxy [amsfz]|oneplus|redmi|xiaomi|mi |realme|oppo|vivo|iqoo|motorola|moto |poco|nokia|nothing phone|google pixel|tecno|infinix|lava|honor|itel|jio)", s) \
            and not re.search(r"\b(tab|tablet|pad|watch|laptop|buds)\b", s):
        return "Phones"
    if re.search(r"^(nokia|samsung galaxy|redmi|realme|oppo|vivo|motorola|lava|itel|tecno|infinix|poco|jio)", s) and re.search(r"\b(smartphone|dual sim|4g|5g)\b", s) \
            and not re.search(r"\b(tab|tablet|pad|watch|laptop|buds|router|dongle|hotspot|wifi)\b", s):
        return "Phones"
    if re.search(r"\b(laptop|notebook|macbook|chromebook)\b", s) and re.search(r"\b(intel|ryzen|core i\d|apple m\d|m1|m2|celeron|pentium|mediatek|snapdragon)\b", s) \
            and not re.search(r"\b(bag|sleeve|stand|table|cooling|skin|keyboard|charger|adapter|backpack|cover|briefcase|controller|headphone|earphone|battery for|screen guard|mouse)\b", s):
        return "Laptops"
    if re.search(r"^(apple .*ipad|apple ipad|samsung galaxy tab|lenovo|realme pad|redmi pad|xiaomi pad|honor pad|oneplus pad|nokia t\d+|alcatel|iball|micromax)", s) \
            and re.search(r"\b(tablet|ipad|galaxy tab|pad|tab m\d+|tab p\d+|tab \w+)\b", s) \
            and not re.search(r"\b(writing tablet|lcd writing|drawing|graphic|graphics|case|cover|stand|protector|keyboard|stylus|pen|holder|charger|cable|kids|learning|mouse|laptop)\b", s):
        return "Tablets"
    if re.search(r"\b(tv|television)\b", s) and re.search(r"\b(\d+ ?cm|inch|inches)\b", s) \
            and not re.search(r"\b(stand|mount|remote|cable|box|stick|cover|bracket|antenna|cleaner)\b", s):
        return "TVs"
    if re.search(r"\b(smart ?watch|smartwatch|fitness band|fitness tracker|apple watch|galaxy watch)\b", s) \
            and not re.search(r"\b(strap|straps|band for|bands for|protector|charger|charging|case|cover|glass|cable)\b", s):
        return "Wearables"
    if re.search(r"\b(earbuds|earphones?|headphones?|headset|neckband|airpods|tws|speaker|soundbar|sound bar|home theat(re|er)|true wireless|in-ear|over-ear|on-ear)\b", s) \
            and not re.search(r"\b(case|cover|holder|stand|adapter|splitter|ear tips|cushion|pads|replacement|hook|hanger|cable for|charger for)\b", s):
        return "Audio"
    if re.search(r"\b(dslr camera|digital slr|slr camera|digital camera|mirrorless camera|instant camera|action camera|camcorder|point and shoot|vlog(?:ging)? camera|gopro hero\w*)\b|^(canon eos|nikon (?:d|z)\d+|sony alpha|fujifilm x-|fujifilm instax mini \d+)", s) \
            and not re.search(r"\b(cctv|security|wifi camera|wi-fi camera|dash ?cam|webcam|lens cap|tripod|bag|film|strap|battery|charger|ring light|protector|gb ram|smartphone|5g|cleaning|kit for|bullet|dome|spy)\b", s):
        return "Cameras" if not re.search(r"\b(4g|dual sim|android \d+|smartphone)\b", s) else None
    if re.search(r"\b(gamepad|game controller|gaming controller|wireless controller|controller for pc|playstation 5 console|nintendo switch)\b", s) \
            and not re.search(r"\b(stand|charger|charging|skin|cover|case|grip|trigger|thumb)\b", s):
        return "Gaming"
    return None


def accessory_category(s):
    # Useful accessories only.
    if re.search(r"\b(charger|power adapter|wall adapter|fast charging adapter)\b", s) and not re.search(r"\b(case|cover|holder|stand)\b", s):
        return "Accessories"
    if re.search(r"\b(cable|charging cable|data cable)\b", s) and re.search(r"\b(usb|type-?c|lightning|hdmi|micro)\b", s) and not re.search(r"\b(organi[sz]er|protector|clip|holder|tie)\b", s):
        return "Accessories"
    if re.search(r"\b(mouse)\b", s) and not re.search(r"\b(mouse ?pad|mousepad|mat)\b", s):
        return "Accessories"
    if re.search(r"\bkeyboard\b", s) and not re.search(r"\b(cover|skin|protector|piano|musical|case for|stand)\b", s):
        return "Accessories"
    if re.search(r"\bpower ?bank\b", s) and not re.search(r"\b(case|cover|pouch)\b", s):
        return "Accessories"
    if re.search(r"\b(laptop bag|laptop backpack|laptop sleeve|backpack)\b", s) and re.search(r"\blaptop\b", s):
        return "Accessories"
    return None


TWO_WORD_BRANDS = {"western digital": "Western Digital", "half moon": "Half Moon", "ant esports": "Ant Esports",
                   "cosmic byte": "Cosmic Byte", "american tourister": "American Tourister", "fire boltt": "Fire-Boltt",
                   "sony bravia": "Sony", "red gear": "Redgear", "mi true": "Xiaomi", "mi smart": "Xiaomi"}


def brand_of(name):
    lower = re.sub(r"[^a-z ]", " ", name.lower()).split()
    if len(lower) >= 2 and " ".join(lower[:2]) in TWO_WORD_BRANDS:
        return TWO_WORD_BRANDS[" ".join(lower[:2])]
    first = re.split(r"[\s(,|]", name.strip(), maxsplit=1)[0]
    key = first.lower().strip("®™.,")
    if key in BRANDS:
        return BRANDS[key]
    if not first:
        return "Generic"
    word = first.strip("®™.,")
    return word if any(c.isupper() for c in word[1:]) or word.isupper() and len(word) <= 4 else word[:1].upper() + word[1:].lower()


def short_name(name):
    text = re.sub(r"\s+", " ", name).strip()
    text = re.split(r"\s[|]\s|\s-\s(?=[A-Z])|\s–\s", text)[0]
    text = re.sub(r"\s*with No Cost EMI.*$", "", text, flags=re.I)
    text = re.sub(r"\s*(?:\*|\bNew Launch\b).*$", "", text, flags=re.I)
    if len(text) > 72:
        cut = text[:72]
        cut = cut[: max(cut.rfind(","), cut.rfind(" "))] if max(cut.rfind(","), cut.rfind(" ")) > 30 else cut
        text = cut.rstrip(" ,-(")
    # Balance a parenthesis that the cut left open.
    if text.count("(") > text.count(")"):
        text = text[: text.rfind("(")].rstrip(" ,-") if text.rfind("(") > 20 else text + ")"
    return text.strip()


def colour_and_key(name):
    """('Power Black', model key without the colour) when the first bracket part is a colour."""
    match = re.search(r"\(([^,()]{2,30}),", name)
    if match and COLOUR.search(match.group(1)) and not re.search(r"\d", match.group(1)):
        colour = match.group(1).strip()
        key = (name[: match.start(1)] + name[match.end(1) + 1:]).lower()
        return colour, re.sub(r"[^a-z0-9]+", " ", key).strip()
    match = re.search(r"[,(]\s*([A-Za-z ]{3,24}?)\s*\)?\s*$", short_name(name))
    return None, re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


SPEC_PATTERNS = [
    ("ram", r"\((?:[^,()]*, )?(\d{1,2}) ?GB(?: RAM)?, ?\d{2,4} ?GB|\b(\d{1,2}) ?GB(?: LPDDR\dX?| DDR\d)? RAM\b", lambda m: f"{m.group(1) or m.group(2)}GB RAM"),
    ("storage", r"\b(\d{2,4} ?(?:GB|TB))(?: (?:SSD|Storage|ROM|eMMC|HDD|NVMe SSD))\b", lambda m: f"{m.group(1).replace(' ', '')} storage" if 'SSD' not in m.group(0) else f"{m.group(1).replace(' ', '')} SSD"),
    ("cpu", r"\b(Intel Core i[3579](?:-\d{4,5}\w*)?|Intel Core (?:Ultra )?\d \w+|Intel Celeron \w+|Intel Pentium \w+|AMD Ryzen [3579] \d{4}\w*|Ryzen [3579] \d{4}\w*|Apple M[123](?: Pro| Max)? chip|M[123] chip|Snapdragon \d{3}\w?(?:\+)?|Snapdragon \d Gen \d|Dimensity \d+|Helio \w+|A1\d Bionic(?: chip)?|Exynos \d+|Unisoc \w+)", lambda m: m.group(1)),
    ("display", r"(\d{2,3}(?:\.\d+)?) ?cm \((\d{2,3}(?:\.\d+)?) ?(?:inch|inches|\")\)", lambda m: f"{m.group(2)}\" display"),
    ("display2", r"\b(\d{1,2}(?:\.\d{1,2})?)[- ]?(?:inch|inches|\"|”)(?! laptop bag)", lambda m: f"{m.group(1)}\" display"),
    ("res", r"\b(4K Ultra HD|Full HD|HD Ready|FHD\+?|QHD\+?|AMOLED|Super AMOLED|OLED|Retina)\b", lambda m: m.group(1)),
    ("hz", r"\b(\d{2,3}) ?Hz\b", lambda m: f"{m.group(1)}Hz refresh rate"),
    ("battery", r"\b(\d{4,5}) ?mAh\b", lambda m: f"{m.group(1)}mAh battery"),
    ("camera", r"\b(\d{2,3}) ?MP\b", lambda m: f"{m.group(1)}MP camera"),
    ("playtime", r"\b(?:up to )?(\d{1,3}) ?(?:hrs?|hours)(?: of)? (?:playtime|playback|battery)\b", lambda m: f"Up to {m.group(1)} hrs playtime"),
    ("anc", r"\b(Active Noise Cancell?ation|ANC|ENC)\b", lambda m: "Noise cancellation" if m.group(1) != "ENC" else "ENC mic"),
    ("watt", r"\b(\d{2,3}) ?W(?:att)?\b(?! RMS)", lambda m: f"{m.group(1)}W"),
    ("five_g", r"\b5G\b", lambda m: "5G"),
    ("gpu", r"\b((?:NVIDIA )?(?:GeForce )?RTX ?\d{4}\w*|GTX ?\d{4}\w*)\b", lambda m: m.group(1)),
    ("os", r"\b(Windows 1[01](?: Home)?|macOS|Chrome OS|Android 1\d|Google TV|Android TV|WebOS|Tizen)\b", lambda m: m.group(1)),
    ("calling", r"\b(Bluetooth Calling|BT Calling)\b", lambda m: "Bluetooth calling"),
    ("wireless", r"\b(Wireless|Bluetooth)\b", lambda m: m.group(1)),
]


def specs_of(name, category):
    specs, seen = [], set()
    skip = {"Audio": {"display", "hz", "res", "os"}, "Accessories": {"display", "hz", "res", "os", "camera"},
            "Gaming": {"display", "hz"}}.get(category, set())
    if category == "Accessories":
        fits = re.search(r"\b(?:up to |for )?(\d{2}(?:\.\d)?)[- ]?(?:inch|inches|\"|”)", name, re.I)
        if fits and re.search(r"\b(bag|backpack|sleeve)\b", name, re.I):
            specs.append(f"Fits up to {fits.group(1)}\" laptops")
    for key, pattern, fmt in SPEC_PATTERNS:
        if key in skip or (key == "display2" and "display" in skip):
            continue
        group = "display" if key == "display2" else key
        if group in seen:
            continue
        match = re.search(pattern, name, flags=re.I)
        if match:
            value = fmt(match).strip()
            if value and value.lower() not in {s.lower() for s in specs}:
                specs.append(value)
                seen.add(group)
        if len(specs) >= 6:
            break
    return specs


TAG_WORDS = ["earbuds", "headphones", "earphones", "neckband", "speaker", "soundbar", "smartwatch", "fitness", "charger",
             "cable", "mouse", "keyboard", "power bank", "backpack", "laptop bag", "gaming", "5g", "android", "iphone",
             "type-c", "wireless", "bluetooth", "noise cancellation", "anc", "4k", "smart tv", "dslr", "mirrorless",
             "instant camera", "gamepad", "macbook", "chromebook", "ipad", "student", "budget"]


def tags_of(name, category, price):
    s = name.lower()
    tags = [category.lower()]
    tags += [word for word in TAG_WORDS if word in s]
    if category == "Audio" and re.search(r"\b(earbuds|tws|true wireless|airpods)\b", s) and "earbuds" not in tags:
        tags.append("earbuds")
    if category == "Wearables":
        tags += ["watch", "smartwatch"]
    if (category == "Phones" and price < 15000) or (category == "Laptops" and price < 40000) or (category in ("Audio", "Wearables") and price < 2000):
        tags.append("budget")
    return list(OrderedDict.fromkeys(tags))[:12]


def slug(text, extra):
    base = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48].strip("-")
    return f"{base}-{hashlib.md5(extra.encode()).hexdigest()[:6]}"


def main(path):
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    products = OrderedDict()
    dropped = {"no category": 0, "no price": 0, "variant merged": 0}
    for row in rows:
        name = re.sub(r"\s+", " ", row["name"]).strip()
        category = category_of(name)
        if not category:
            dropped["no category"] += 1
            continue
        price = money(row.get("discount_price")) or money(row.get("actual_price"))
        if not price or price < 99:
            dropped["no price"] += 1
            continue
        mrp = money(row.get("actual_price"))
        rating = rating_of(row.get("ratings"))
        reviews = reviews_of(row.get("no_of_ratings")) if rating else None
        if rating is None or rating < 3.0 or (reviews or 0) < 5:
            dropped["low or no rating"] = dropped.get("low or no rating", 0) + 1
            continue
        if re.match(r"^(iphone|apple iphone)\b", name, re.I) and category != "Phones" or re.match(r"^(generic|unbranded)\b", name, re.I):
            dropped["knock-off or generic"] = dropped.get("knock-off or generic", 0) + 1
            continue
        colour, key = colour_and_key(name)
        key = f"{category}:{re.sub(r'[^a-z0-9]+', ' ', short_name(name).lower()).strip()}" if not colour else f"{category}:{key}"
        if key in products:
            existing = products[key]
            if colour and colour not in existing["colours"]:
                existing["colours"].append(colour)
            # Keep the listing with the most reviews as the main one.
            if (reviews or 0) > (existing["reviewCount"] or 0):
                existing.update(price=price, listPrice=mrp if mrp and mrp > price else None, rating=rating, reviewCount=reviews, image=row["image"])
            dropped["variant merged"] += 1
            continue
        display = short_name(name)
        if colour:
            display = re.sub(r"\(\s*" + re.escape(colour) + r"\s*,\s*", "(", display)
        products[key] = {
            "id": slug(display, name),
            "name": display,
            "brand": brand_of(name),
            "category": category,
            "price": price,
            "listPrice": mrp if mrp and mrp > price else None,
            "rating": rating,
            "reviewCount": reviews,
            "colours": [colour] if colour else [],
            "description": name,
            "specs": specs_of(name, category),
            "image": row["image"] or None,
            "tags": tags_of(name, category, price),
        }
    items = []
    family = {}
    same_name = {}
    for item in products.values():
        # Same cleaned name in the same category = the same product listed twice (often one per colour).
        name_key = (item["category"], re.sub(r"[^a-z0-9]+", " ", item["name"].lower()).strip())
        twin = same_name.get(name_key)
        if twin:
            for colour in item["colours"]:
                if colour not in twin["colours"]:
                    twin["colours"].append(colour)
            if len(item["specs"]) > len(twin["specs"]):
                twin["specs"] = item["specs"]
            dropped["variant merged"] += 1
            continue
        same_name[name_key] = item
        fam = (item["category"], item["brand"], item["rating"], item["reviewCount"], tuple(item["specs"])) if (item["reviewCount"] or 0) >= 50 else None
        twin = family.get(fam) if fam else None
        if twin and abs(twin["price"] - item["price"]) <= 0.25 * max(twin["price"], item["price"]):
            for colour in item["colours"]:
                if colour not in twin["colours"]:
                    twin["colours"].append(colour)
            dropped["variant merged"] += 1
            continue
        if fam:
            family[fam] = item
        items.append(item)
    # Most-reviewed first inside each category, so "Featured" shows popular products first.
    order = ["Laptops", "Phones", "Tablets", "Audio", "Wearables", "TVs", "Cameras", "Gaming", "Accessories"]
    items.sort(key=lambda p: (order.index(p["category"]), -math.log10((p["reviewCount"] or 0) + 1), p["price"]))
    ids = set()
    for item in items:
        while item["id"] in ids:
            item["id"] += "x"
        ids.add(item["id"])
    OUT.write_text(json.dumps(items, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    by = OrderedDict((c, sum(1 for p in items if p["category"] == c)) for c in order)
    print(f"{len(rows)} rows -> {len(items)} products", dict(by), dropped)


if __name__ == "__main__":
    main(sys.argv[1])
