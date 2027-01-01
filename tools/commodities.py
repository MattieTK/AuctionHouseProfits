"""Fetch one consistent set of WoW Forever commodity listings and inferred sales, in copper per unit."""
import gzip
import json
import time
import urllib.request

API = "https://auctionhouse.tk.gg/api/"
HEADERS = {
    "User-Agent": "AuctionHouseProfits/1.0",
    "X-Client-Name": "Auction House Profits",
    "X-Contact-Details": "https://github.com/MattieTK/AuctionHouseProfits/issues",
    "Accept": "application/json",
    "Accept-Encoding": "gzip",
}
# The API's ruleset field is shared. grp distinguishes the actual markets.
MARKETS = {f"{r}-{g}-{f}" for r in ("eu", "us") for g in (1, 2, 4, 5)
           for f in ("alliance", "horde", "neutral")}


def fetch(path):
    with urllib.request.urlopen(urllib.request.Request(API + path, headers=HEADERS), timeout=45) as response:
        body = response.read()
        if response.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
        return json.loads(body)


def market(house):
    return f"{house['region']}-{house['grp']}-{house['faction']}"


def integer(x, minimum=1):
    return type(x) is int and minimum <= x < 2**53


def validate(quote):
    ask, listed, sold, average = quote
    if (not integer(ask) or not integer(listed)
            or (sold is not None and not integer(sold, 0))
            or (not integer(average) if sold else average is not None)):
        raise ValueError("Invalid daily commodity figures")


def extract(house, data, now):
    key = house["key"]
    stamp = data["t"]
    if (data["house"]["key"] != key or market(data["house"]) != market(house)
            or type(stamp) is not int or stamp != data["house"]["snapshot"]
            or stamp < house["snapshot"] or not 0 <= now - stamp // 1000 <= 3 * 3600):
        raise ValueError(f"{key}: stale or mismatched snapshot")
    if len(data["items"]) != data["house"]["items"]:
        raise ValueError(f"{key}: incomplete overview")
    ask, listed, volume, paid, hours = (data["f"].index(field) for field in
                                        ("ask", "listed", "vol24", "value24", "flowHours"))
    prices = {}
    for row in data["items"]:
        if row.get("nc"):
            continue
        values = row["o"]
        if values[ask] is None:
            continue
        item = row["id"]
        if type(item) is not int or not 0 < item < 2**31 or str(item) in prices:
            raise ValueError(f"{key}: invalid commodity id")
        # Missing coverage and zero sales mean different things.
        sold, average = None, None
        if values[hours] == 24 and values[volume] is not None:
            sold = values[volume]
            if not integer(sold, 0):
                raise ValueError(f"{key}: invalid sales volume")
            if sold:
                total = values[paid]
                if not integer(total, sold):
                    raise ValueError(f"{key}: invalid sales value")
                average = (total + sold // 2) // sold
        quote = [values[ask], values[listed], sold, average]
        validate(quote)
        prices[str(item)] = quote
    if not prices:
        raise ValueError(f"{key}: no commodity prices")
    return {"time": stamp // 1000, "prices": prices}


def collect(get=fetch):
    result = {}
    for house in get("markets")["houses"]:
        name = market(house)
        if name not in MARKETS:
            continue
        if name in result:
            raise ValueError(f"Duplicate market: {name}")
        data = get(f"m/{house['key']}?v={house['snapshot']}")
        result[name] = extract(house, data, int(time.time()))
        if not any(q[2] is not None for q in result[name]["prices"].values()):
            raise ValueError(f"{name}: no complete 24h sales coverage")
    if result.keys() != MARKETS:
        raise ValueError(f"Missing markets: {sorted(MARKETS - result.keys())}")
    return result


def to_lua(houses):
    # Separate prototypes keep each market well below Lua 5.1's constant limit.
    lines = ["-- auctionhouse.tk.gg: ask, units listed, estimated 24h sales, average paid (copper).",
             "local _, ns = ...", "local houses = {}", "ns.Commodities = houses"]
    if houses.keys() != MARKETS:
        raise ValueError("Incomplete market set")
    for key, house in sorted(houses.items()):
        stamp = house["time"]
        if type(stamp) is not int or not house["prices"]:
            raise ValueError(f"{key}: invalid snapshot")
        lines.append(f'houses["{key}"] = (function() return {{ time = {stamp}, prices = {{')
        for item, quote in sorted(house["prices"].items(), key=lambda pair: int(pair[0])):
            if not 0 < int(item) < 2**31:
                raise ValueError(f"{key}: invalid item id")
            validate(quote)
            fields = ",".join("nil" if n is None else str(n) for n in quote)
            lines.append(f"[{int(item)}]={{{fields}}},")
        lines.append("} } end)()")
    return "\n".join(lines) + "\n"


def changes(before, after):
    """Compare quotes by house and item. Timestamp changes never count."""
    count = 0
    for key in MARKETS:
        old, new = before[key], after[key]
        if new["time"] <= old["time"]:
            raise ValueError(f"{key}: snapshot did not advance")
        a, b = old["prices"], new["prices"]
        if len(b) < len(a) * 0.75:
            raise ValueError(f"{key}: commodity coverage dropped by over a quarter")
        count += sum(a.get(i) != b.get(i) for i in a.keys() | b.keys())
    return count
