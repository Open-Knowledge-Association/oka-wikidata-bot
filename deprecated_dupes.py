"""Statements OKA bot added beside the same value with deprecated rank (Pallor, User talk:7804j, 5 December 2026: on
Q60818915 'politician' and 'pastor' came back at normal rank beside the same values deprecated as misinformation).
build() compared the entry only with statements of normal or preferred rank; fixed by dictionaries.marked_wrong.

This finds such statements on the items the bot edited (from the run logs) and removes those whose references are
all the bot's (stated in one of its works, with the entry's ID). The deprecated statement stays as it was.

    python deprecated_dupes.py LOG...           what would change
    python deprecated_dupes.py LOG... --save    the removals (log deprecated_dupes.csv)
"""
import csv
import datetime
import json
import sys
from pathlib import Path

import dictionaries as d
import sources3  # noqa: F401  (registers task 3's works in d.WORKS)

HERE = Path(__file__).parent
OUT = HERE / "deprecated_dupes.csv"
TALK = "[[User talk:7804j#Repeated entry of data marked as deprecated|reported by Pallor]]"
ERROR_IN_SOURCE = "Q29998666"


def bot_ref(ref, works):
    """A reference the bot adds: stated in one of its works, with that work's ID."""
    snaks = ref.get("snaks", {})
    stated = {s.get("datavalue", {}).get("value", {}).get("id") for s in snaks.get("P248", [])}
    return any(q in works and works[q] in snaks for q in stated)


def shown(v):
    v = v["value"]
    return (v.get("id") or v.get("time", "")[1:11]) if isinstance(v, dict) else str(v)


def save(site, qid, claims, baserevid, summary):
    from pywikibot.data import api
    from pywikibot.exceptions import APIError
    from common import edit_slot
    try:
        edit_slot()
        r = api.Request(site=site, parameters={"action": "wbeditentity", "id": qid, "data": json.dumps({"claims": claims}),
                                               "bot": 1, "baserevid": baserevid, "token": site.tokens["csrf"],
                                               "summary": summary}).submit()
        return r["entity"]["lastrevid"], None
    except APIError as e:
        return None, f"refused by Wikidata: {e.code}"


def main():
    save_ = "--save" in sys.argv
    works = {wq: idp for wq, idp, *_ in d.WORKS.values()}
    qids = set()
    for path in (a for a in sys.argv[1:] if not a.startswith("--")):
        for r in csv.DictReader(open(path, encoding="utf-8")):
            q = r.get("item") or r.get("qid")
            if r.get("revid") and q:
                qids.add(q)
    done = {r["qid"] for r in csv.DictReader(open(OUT, encoding="utf-8"))} if OUT.exists() else set()
    qids = sorted(qids - done)
    print(f"{len(qids)} items edited by the bot to look at", flush=True)
    site = None
    if save_:
        from common import bot_site
        site = bot_site(1)
    found = 0
    new = not OUT.exists()
    with open(OUT if save_ else "nul" if sys.platform == "win32" else "/dev/null", "a", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        if new and save_:
            w.writerow(["time", "qid", "removed", "deprecated_by", "revid", "result"])
        for i in range(0, len(qids), 50):
            live = d.items(qids[i:i + 50])
            for q, ent in live.items():
                remove, what, whose = [], [], set()
                for pid, cs in ent.get("claims", {}).items():
                    dep = [c for c in cs if c["rank"] == "deprecated" and c["mainsnak"]["snaktype"] == "value"]
                    if not dep:
                        continue
                    for c in cs:
                        if c["rank"] == "deprecated" or c["mainsnak"]["snaktype"] != "value" or not c.get("references") \
                                or not all(bot_ref(r, works) for r in c["references"]):
                            continue
                        f = {"pid": pid, "value": c["mainsnak"]["datavalue"],
                             "qualifiers": {p: [x["datavalue"] for x in xs if "datavalue" in x]
                                            for p, xs in c.get("qualifiers", {}).items()}}
                        cited = {s.get("datavalue", {}).get("value", {}).get("id") for r in c["references"]
                                 for s in r.get("snaks", {}).get("P248", [])}
                        live_id = any(works.get(w) == pid for w in cited)     # the work's own ID, read live
                        twins = [x for x in dep if d.marked_wrong([x], f, live_id=live_id)]
                        if not twins:
                            continue
                        remove.append({"id": c["id"], "remove": ""})
                        what.append(f"{pid} {shown(c['mainsnak']['datavalue'])}")
                        own = all(x.get("references") and all(bot_ref(r, works) for r in x["references"]) for x in twins)
                        why = sorted({q.get("datavalue", {}).get("value", {}).get("id", "?")
                                      for x in twins for q in x.get("qualifiers", {}).get("P2241", [])}) or ["no reason"]
                        whose.add(("a statement citing one of the bot's works" if own else "an editor")
                                  + f" ({', '.join(why)})")
                if not remove:
                    continue
                found += 1
                print(q, "|", "; ".join(what), "| deprecated by", ", ".join(sorted(whose)), flush=True)
                if not save_:
                    continue
                summary = (f"Removed {', '.join(what)}: OKA bot had added the value again beside the same value with "
                           f"deprecated rank (bot error, {TALK})")
                rev, err = save(site, q, remove, ent.get("lastrevid"), summary)
                w.writerow([datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), q,
                            "; ".join(what), ", ".join(sorted(whose)), rev or "", err or "removed"])
                fh.flush()
            if (i // 50) % 20 == 19:
                print(f"{i + 50} of {len(qids)} items looked at, {found} with such statements", flush=True)
    print(f"done: {found} items with such statements")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
