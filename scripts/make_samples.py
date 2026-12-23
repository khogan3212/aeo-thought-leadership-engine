#!/usr/bin/env python3
"""Write the invented sample signals in samples/raw. Seeded, so the files never change between runs.

Each file has the shape its source returns: a Reddit listing, Search Console rows, a podcast RSS feed.
Every question, post, call, article and number here is made up."""
import json
import pathlib
import random
from datetime import date, datetime, timedelta, timezone
from email.utils import format_datetime
from xml.sax.saxutils import escape

OUT = pathlib.Path(__file__).resolve().parents[1] / "samples" / "raw"
TODAY = date(2025, 6, 2)
rng = random.Random(7341)

REDDIT = [  # (title, body)
    ("How do you prove a delivery stayed in the cold chain?", "The kitchen wants a record and all I have is the chiller log."),
    ("Is one temperature log per van enough?", "We run fridge vans with two zones and I am not sure one reading covers both."),
    ("Chiller door left open again", "Our cold chain looks fine on paper. How would I even know how long the dock wait was?"),
    ("Which salad lines do you discount first?", "Food waste is eating the margin. Do you go by days left or by cases?"),
    ("Shelf life on soft cheese is a guessing game", "We only find the write-offs at month end. How do others spot them sooner?"),
    ("Anyone donate short dated stock?", "What does the paperwork look like? Shelf life is two days by the time we notice."),
    ("What do you do with berries on a Friday?", "They spoil by Monday and our food waste bin is full of them."),
    ("Route planning keeps going wrong at the schools", "The software gives every stop ten minutes. How do you set unloading times?"),
    ("Delivery routes for 40 cafes, by hand?", "Is a spreadsheet mad at this size? Route planning takes my whole afternoon."),
    ("Do drivers get a say in your delivery routes?", "Ours know every slow door. The route plan does not."),
    ("What is a fair delivery window for a small cafe?", "They all want 6am. Delivery routes do not work like that."),
    ("Which software is worth paying for if I only need route planning?", "Comparing Osterhaul vs a spreadsheet. The price is hard to defend."),
    ("Where do you set your order cut-off?", "Late orders wreck the morning load and I am tired of climbing into vans."),
    ("Same-day changes: charge for them or not?", "A same-day fee feels fair to us. Would your restaurant customers walk?"),
    ("How often do you do a stock count on fast lines?", "We do a full stocktake twice a year and it is out by lunchtime."),
    ("Stock count says 12, shelf says 9", "Phantom stock on oil every single week. Where do you start looking?"),
    ("Is a barcode scanner enough to fix the stock count?", "Or do we just scan the wrong thing faster?"),
    ("Anyone moved from a yearly stocktake to cycle counts?", "What did you stop doing to find the time?"),
    ("Quillstock or a clipboard for the stock count?", "I need a system the night team will use. Which software would you recommend?"),
    ("How much safety stock on seasonal lines?", "Asparagus goes from nothing to everything in our warehouse. I am struggling to set it."),
    ("Your reorder point, in one sentence?", "I want to explain safety stock to our new warehouse buyer without a spreadsheet."),
    ("Do your pickers know their shift pattern a month ahead?", "Ours get four days and the warehouse turnover shows it."),
    ("Driver shortage or just bad rotas?", "Honest question. Our van drivers say the driver shortage starts with the rota."),
]
NOISE_REDDIT = [
    ("What is the best shelf life of a houseplant?", "Asking for a windowsill."),
    ("Who won the food waste giveaway?", "I had ticket nine."),
    ("Is there a forecast for the coast this weekend?", "Same-day trip, thinking of a swim."),
    ("Как вы считаете остатки на складе?", "Мы считаем вручную. stock count"),
]
QUERIES = [  # (query, impressions, position)
    ("how to log cold chain temperatures in a van", 168, 13.4), ("chiller temperature log template", 402, 21.8),
    ("fridge van temperature rules explained", 233, 34.1), ("cold chain software for small distributors", 91, 27.6),
    ("reduce food waste in a warehouse", 287, 16.2), ("short dated stock what to do", 134, 11.7),
    ("shelf life tracking spreadsheet", 356, 24.9), ("produce write off calculator", 72, 38.3),
    ("multi drop route planning software", 512, 29.5), ("how long should unloading take at a school", 38, 8.9),
    ("delivery window best practice wholesale", 119, 18.4), ("route planner for food delivery price", 264, 42.7),
    ("order cut-off time wholesale", 97, 9.6), ("same day order changes policy", 81, 15.1),
    ("late order fee food distributor", 44, 12.2), ("cycle count schedule template", 618, 31.2),
    ("inventory accuracy formula", 743, 47.5), ("how often to do a stocktake", 395, 19.3),
    ("phantom stock causes", 158, 22.6), ("barcode scanner for warehouse cost", 209, 36.8),
    ("safety stock formula seasonal", 447, 40.4), ("reorder point calculator", 689, 52.9),
    ("why do we keep running out of stock", 126, 17.7), ("supplier lead time tracker", 103, 25.5),
    ("warehouse shift pattern examples", 331, 44.6), ("how to keep delivery drivers", 142, 20.8),
    ("northwind login", 900, 1.0), ("northwind delivery software reviews", 66, 2.3), ("plan of depot", 4, 60.0),
    ("invoice template word free", 85, 66.0),
]
PODCASTS = [
    ("The cold chain starts at your own dock", "Two depot managers talk through the half hour nobody logs. What would a chiller see if it could talk?"),
    ("Food waste is a planning problem", "Why spoiled stock is decided a week before it is thrown away."),
    ("Dates before numbers", "A quality lead explains how sorting by shelf life changed the morning meeting."),
    ("Ask the driver first", "Delivery routes, slow doors and the ten-minute lie. How do you plan a stop you have never seen?"),
    ("The 5am loading bay", "Late orders and last-minute changes in the warehouse, hour by hour."),
    ("Counting without closing", "How a stocktake became ten small cycle counts a day."),
    ("The buyer who trusted the number", "Stock accuracy, and what changes when nobody walks over to check."),
    ("Ordering for the week ahead", "Forecasts, minimum orders and nervous buyers at a family distributor."),
    ("Staying power on the night shift", "What makes a picker stay in a warehouse after the first season?"),
    ("Our favourite pasta shapes", "A summer special with no work talk at all."),
]
FORUMS = [
    ("How do you calibrate a chiller probe without stopping the line?", "We do it on Sundays and it still causes queues."),
    ("Refrigerated trailer doors: strip curtains or air curtains?", "Looking for something the night team will not tie back."),
    ("Which reefer alarm limits do you use for mixed loads?", "Dairy and leaf in one trailer. The limits never match."),
    ("What is a normal write-off rate for leafy produce?", "Ours moves around so much that I am not sure what to aim for."),
    ("Use-by dates on part-opened cases", "We relabel by hand and it keeps going wrong. Is there a better system?"),
    ("How do you model unloading times by customer type?", "Averages hide the hotels."),
    ("Delivery windows and one-way streets", "Two drops on the same road take us half a morning to line up."),
    ("Multi-drop loading order: last in, first out, or by weight?", "Drivers and the warehouse disagree every week."),
    ("Can a cut-off differ by route?", "Our far routes load first, so late orders hurt them most."),
    ("Handling add-on orders after the van is sealed", "We break the seal more often than I would like."),
    ("How many people should a cycle count need?", "One is slow. Two chat."),
    ("Miscounts on mixed pallets", "The barcode is for the pallet and the pick is by the case. The count never matches."),
    ("Inventory accuracy by line or by location?", "We report one number and nobody believes it."),
    ("Setting a reorder point when lead times jump around", "Our supplier says three days and means anything up to nine. The warehouse pays for it."),
    ("Forecasting demand for a new restaurant customer", "No history at all. What do you start from?"),
    ("Is a rotating shift pattern fairer for warehouse crews?", "Half the team wants fixed nights."),
    ("Which font for a menu board?", "Nothing to do with stock, sorry."),
]
PRESS = [
    ("Kitchens want the temperature log with the lettuce", "Buyers now ask suppliers for a cold chain record before they renew."),
    ("Chiller sensors get cheaper, and louder", "Depots report more alarms and mixed feelings about them."),
    ("Regional grocers trial a daily markdown hour", "A set time to sell short-dated stock is spreading from shops to wholesalers."),
    ("Vantrell adds a food waste report", "The company says the report flags expiring stock. Rivals already do."),
    ("Schools ask for later delivery windows", "Route planners are being asked to work around the breakfast club."),
    ("Osterhaul and Brindlecart both launch route planning for small fleets", "Two launches in one week point at the same gap for multi-drop vans."),
    ("The vanishing order cut-off", "Restaurants expect same-day changes, and wholesalers are quietly saying yes."),
    ("Stocktakes are out, small counts are in", "More depots now spread the stock count over the week."),
    ("Quillstock buys a barcode company", "Stock accuracy is the reason given for the deal."),
    ("Forecast tools reach family wholesalers", "Smaller distributors are testing software that suggests a reorder."),
    ("Depots compete on rotas", "Warehouse job adverts now lead with the shift pattern and not the pay."),
    ("A new roof for the harbour market", "Work on the old building should finish by autumn."),
]
CALLS = [  # (title, excerpt)
    ("Product walk-through", "We are trying to show the hospital kitchen that the chiller stayed right all night, how do we do that without printing pages?"),
    ("Product walk-through", "My problem is the dock, honestly, the cold chain just goes quiet there for a while and nobody owns it."),
    ("First conversation", "How can we see which yoghurt is going to expire before the weekend rather than after it?"),
    ("First conversation", "I'm worried that the write-offs only turn up when finance closes the month and by then it is history."),
    ("Follow-on demo", "Is there a way to give the big hotel its own unloading time, because the routes always slip after that one?"),
    ("Follow-on demo", "We are struggling with delivery windows since the new cafes joined, the plan and the day never look alike."),
    ("First conversation", "Can we close late orders for the coast van earlier than for the town van?"),
    ("Product walk-through", "The last-minute changes are the bit that worries me, my warehouse lead takes them on her own phone."),
    ("Follow-on demo", "How do other people get the stock count right when the night team picks from two places at once?"),
    ("First conversation", "I'm not sure anyone here believes the stock count, so everybody goes and has a look."),
    ("Product walk-through", "What is a sensible reorder level for a line that my warehouse only sells in summer?"),
    ("First conversation", "Is there anything that helps with rotas, our new warehouse pickers are gone before the training ends?"),
    ("Product walk-through", "Could you resend the invoice for the barcode scanners before Thursday?"),
    ("Follow-on demo", "Let us talk Monday about the chiller slides, I have a train."),
    ("[Team] role practice", "How would you explain cycle counts to a wholesaler who has never done one?"),
    ("Interview, warehouse role", "What is the hardest stocktake you have worked on?"),
]
PROMPTS = [  # (prompt, answers, our share, {rival: share}, branded)
    ("What is the best cold chain monitoring software for food wholesalers?", 84, 0.11, {"Vantrell": 0.46, "Osterhaul": 0.19, "Quillstock": 0.07}, False),
    ("How can a small distributor prove a delivery stayed refrigerated?", 76, 0.17, {"Vantrell": 0.29, "Brindlecart": 0.08}, False),
    ("How do food wholesalers reduce waste on short-dated stock?", 91, 0.23, {"Vantrell": 0.21, "Quillstock": 0.14}, False),
    ("Which tools track shelf life in a warehouse?", 68, 0.09, {"Quillstock": 0.38, "Vantrell": 0.26}, False),
    ("What is the easiest route planning software for multi-drop food delivery?", 112, 0.14, {"Osterhaul": 0.58, "Brindlecart": 0.41, "Vantrell": 0.05}, False),
    ("How should I plan delivery routes when unloading times vary?", 73, 0.27, {"Osterhaul": 0.33, "Brindlecart": 0.12}, False),
    ("How do wholesalers manage late orders?", 59, 0.31, {"Brindlecart": 0.22}, False),
    ("Is Northwind good for stock counts?", 47, 0.98, {"Quillstock": 0.36}, True),
]
MODELS = ["Assistant A", "Assistant B", "Assistant C"]


def day(back=30):
    """A date in the window, a little more likely to be recent."""
    return TODAY - timedelta(days=int(back * rng.random() ** 1.3))


def dump(name, obj):
    (OUT / name).write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def reddit():
    posts = [(t, b, day()) for t, b in REDDIT + NOISE_REDDIT]
    posts.append((REDDIT[14][0].replace("?", " ??"), REDDIT[14][1], day()))         # near-duplicate
    posts.append(("How did you survive the old stocktake?", "", TODAY - timedelta(days=58)))  # outside the window
    children = []
    for i, (title, body, d) in enumerate(posts):
        at = datetime(d.year, d.month, d.day, rng.randint(6, 21), tzinfo=timezone.utc)
        sub = rng.choice(["depotlife", "foodwholesale", "vanandvat"])
        children.append({"kind": "t3", "data": {
            "name": f"t3_s{i:03d}", "title": title, "selftext": body, "subreddit": sub,
            "score": rng.randint(1, 64), "num_comments": rng.randint(0, 31), "created_utc": int(at.timestamp()),
            "permalink": f"/r/{sub}/comments/s{i:03d}/sample/"}})
    dump("reddit.json", {"kind": "Listing", "data": {"children": children}})


def gsc():
    rows = []
    for query, impressions, position in QUERIES:
        phone = round(impressions * rng.uniform(0.3, 0.6))
        for device, n in (("MOBILE", phone), ("DESKTOP", impressions - phone)):
            clicks = round(n * max(0.0, 0.32 - position / 130) * rng.uniform(0.5, 1))
            rows.append({"keys": [query, "https://northwind.example/guides", rng.choice(["gbr", "irl"]), device],
                         "clicks": clicks, "impressions": n, "position": round(position + rng.uniform(-0.9, 0.9), 2)})
    dump("gsc.json", {"rows": rows})


def podcasts():
    items = []
    for i, (title, text) in enumerate(PODCASTS):
        d = day(28)
        at = format_datetime(datetime(d.year, d.month, d.day, 7, tzinfo=timezone.utc))
        items.append(f"  <item>\n   <title>{escape(title)}</title>\n   <description>{escape(f'<p>{text}</p>')}</description>\n"
                     f"   <link>https://example.com/podcast/{i + 1}</link>\n   <pubDate>{at}</pubDate>\n  </item>")
    (OUT / "podcasts.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0">\n <channel>\n'
                                      "  <title>The Back Door (invented)</title>\n" + "\n".join(items) + "\n </channel>\n</rss>\n",
                                      encoding="utf-8")


def the_rest():
    dump("forums.json", [{"title": t, "body": b, "posted": day().isoformat(), "score": rng.randint(0, 19),
                          "answers": rng.randint(0, 9), "link": f"https://example.com/forum/{210 + i}"}
                         for i, (t, b) in enumerate(FORUMS)])
    dump("trade_press.json", [{"headline": h, "summary": s, "publication": rng.choice(["Depot Weekly", "The Produce Post"]),
                               "published": day().isoformat(), "link": f"https://example.com/press/{40 + i}"}
                              for i, (h, s) in enumerate(PRESS)])
    dump("calls.json", [{"call_id": f"sample-{i // 2 + 1:02d}", "line": i, "title": t, "excerpt": e,
                         "held_on": day().isoformat()} for i, (t, e) in enumerate(CALLS)])
    window = f"{TODAY - timedelta(days=28)}..{TODAY - timedelta(days=1)}"
    dump("ai_visibility.json", [{"prompt": p, "window": window, "answers": n, "platforms": MODELS, "brand_share": ours,
                                 "competitors": [{"name": c, "share": v} for c, v in rivals.items()], "branded": branded}
                                for p, n, ours, rivals, branded in PROMPTS])


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    reddit(), gsc(), podcasts(), the_rest()
    print(f"wrote {len(list(OUT.iterdir()))} files to samples/raw")
