"""data/ の記録から dist/（日本語 / と英語 /en/）を作る。標準ライブラリだけで動く。"""
import datetime as dt
import html
import json
import os
import pathlib
import shutil
import statistics as st

from strings import ABOUT, ATTR, MO, ROUTES, T, WD

ROOT = pathlib.Path(__file__).resolve().parent
PET = dt.timezone(dt.timedelta(hours=-5))
JST = dt.timezone(dt.timedelta(hours=9))
CAP = 1000
D = dt.date.fromisoformat
E = html.escape


def day(d, L):
    return f"{d.month}/{d.day}（{WD['ja'][d.weekday()]}）" if L == "ja" else f"{WD['en'][d.weekday()]} {d.day} {MO[d.month-1]}"


def hm(iso, tz=PET):
    return dt.datetime.fromisoformat(iso).astimezone(tz).strftime("%-H:%M")


def in_high(entry, cfg):
    return any(D(a) <= entry <= D(b) for a, b in cfg["high_season_entry"])


def holiday(sale):
    return (sale.month, sale.day) >= (12, 24) or (sale.month, sale.day) <= (1, 5)


def forecast(sale, daily, cfg):
    """(見込みの平均, 出さない理由のキー)"""
    prev = [daily.get((sale - dt.timedelta(days=i)).isoformat()) for i in range(1, 8)]
    if None in prev:
        return None, "why_missing"
    if in_high(sale + dt.timedelta(days=1), cfg):
        return None, "why_high"
    if holiday(sale):
        return None, "why_holiday"
    if max(prev) >= 900:
        return None, "why_near"
    return st.mean(prev), ""


def backtest(daily, cfg):
    errs = []
    for k, v in daily.items():
        p, _ = forecast(D(k), {a: b for a, b in daily.items() if a < k}, cfg)
        if p:
            errs.append(abs(v - p))
    return sorted(errs)


def sellout(rows):
    """(最後に残りがあった時刻, 1,000枚に達した最初の時刻)"""
    prev = None
    for r in rows:
        if r.get("turns") is None:
            continue
        if r["turns"] >= CAP:
            return prev, r["t"]
        prev = r["t"]
    return None


def page(L, cfg, daily, samples, now, site):
    t = T[L]
    up = "" if L == "ja" else "../"
    today = now.date()
    days = sorted(daily)
    last, week = days[-1], days[-7:]
    rows_today = [r for r in samples.get(today.isoformat(), []) if r.get("turns") is not None]
    live = bool(rows_today and rows_today[-1]["turns"] > 0)
    shown = min(rows_today[-1]["turns"] if live else daily[last], CAP)
    if live:
        sub = t["gauge_live"].format(t=hm(rows_today[-1]["t"]), j=hm(rows_today[-1]["t"], JST))
    else:
        sub = t["gauge_sub"].format(d=day(D(last), L))

    full = [k for k in week if daily[k] >= CAP]
    hi = max(week, key=lambda k: daily[k])
    lead = t["lead_some"].format(k=len(full)) if full else t["lead_none"].format(d=day(D(hi), L), n=daily[hi])

    wk = ""
    for k in reversed(week):
        n, s = daily[k], sellout(samples.get(k, []))
        if n < CAP:
            note = t["not_sold"]
        elif s:
            note = t["sold_at"].format(a=f"{hm(s[0])}–" if s[0] else "", b=hm(s[1]))
        else:
            note = t["sold_unknown"]
        c = ' class="full"' if n >= CAP else ""
        wk += (f'<tr{c}><th scope="row">{day(D(k), L)}</th><td class="bar"><i style="width:{min(n, CAP)/10}%"></i></td>'
               f'<td class="n">{n:,}</td><td class="st">{note}</td></tr>')

    target = today + dt.timedelta(days=1) if rows_today and rows_today[-1]["turns"] >= CAP else today
    p, why = forecast(target, daily, cfg)
    errs = backtest(daily, cfg)
    w = errs[int(len(errs) * .8)] if errs else 0
    if p:
        a, b = max(0, round((p - w) / 10) * 10), min(CAP, round((p + w) / 10) * 10)
        fc = f'<p class="big">{t["fc_big"].format(d=day(target, L), a=a, b=b)}</p><p>{t["fc_p"].format(m=round(p), n=len(errs), w=round(w))}</p>'
    else:
        fc = f'<p class="big">{t["fc_no"].format(d=day(target, L))}</p><p>{t[why]}</p>'

    # ルート別の残り：記録した日ごとに [時刻, 各ルートの残り]
    board, caps = {}, {}
    for k, v in list(samples.items())[-14:]:
        pts = []
        for r in v:
            if r.get("routes"):
                x = dt.datetime.fromisoformat(r["t"])
                caps |= {q: c for q, (c, _) in r["routes"].items()}
                pts.append([x.strftime("%-H:%M"), x.astimezone(JST).strftime("%-H:%M"), [r["routes"].get(q, [0, 0])[1] for q in ROUTES["ja"]]])
        if pts:
            e = next(r["entry"] for r in reversed(v) if r.get("entry"))
            board[k] = {"l": day(D(k), L), "e": day(D(e), L), "p": pts}

    # ルート別の入場時間（公式の別表）。入場日の年より前の表は出さない
    slots = slot_qa = ""
    sl = json.loads((ROOT / "data/slots.json").read_text("utf-8"))
    ent = today + dt.timedelta(days=1)
    keys = [k for k in sl["tables"] if int(k[:4]) >= ent.year]
    cur = f'{ent.year}{"h" if in_high(ent, cfg) else "r"}'
    if cur in keys:
        nb = lambda q: q.replace("-", "\u2011")
        name = lambda k: t["sl_x" if k[4] == "h" else "sl_r"].format(y=k[:4])
        tabs = "".join(f'<button type="button" aria-pressed="{"true" if k == cur else "false"}" data-k="{k}">{name(k)}</button>' for k in keys)
        body = ""
        for k in keys:
            s, rows = sl["tables"][k], ""
            for i, h in enumerate(sl["hours"]):
                rows += f'<tr><th scope="row">{h}:00</th>' + "".join(
                    f'<td><b>{a[i]}</b><small>{t["sl_web"].format(n=b[i])}</small></td>' if a[i] + b[i] else f'<td class="x"><span>{t["sl_none"]}</span></td>'
                    for a, b in zip(s["win"], s["web"])) + "</tr>"
            head = "".join(f'<th scope="col"><b>{nb(q)}</b><small>{ROUTES[L][q]}</small></th>' for q in sl["routes"])
            foot = "".join(f"<td><b>{sum(a)}</b></td>" for a in s["win"])
            ex = ""
            if s.get("extra"):
                y0 = k[:4]
                def rng(a, b):
                    a, b = max(a, f"{y0}-01-01"), min(b, f"{y0}-12-31")
                    f = (lambda d: f"{d.month}/{d.day}") if L == "ja" else (lambda d: f"{d.day} {MO[d.month-1]}")
                    return f(D(a)) if a == b else f(D(a)) + ("〜" if L == "ja" else "–") + f(D(b))
                hs = [rng(a, b) for a, b in cfg["high_season_entry"] if a[:4] <= y0 <= b[:4]]
                sep0 = "、" if L == "ja" else ", "
                ex = f'<h3>{t["sl_ex"]}</h3><ul class="ex">' + "".join(
                    f'<li><b>{nb(q)} {t["sl_exn"][q]}</b>{sep0.join(f"{h}:00" for h in v)}</li>' for q, v in s["extra"].items()) + f'</ul><p class="note">{t["sl_hs"].format(y=y0, x=sep0.join(hs))}</p>'
            body += (f'<div data-t="{k}"{"" if k == cur else " hidden"}><table class="slots"><caption>{name(k)}</caption><thead><tr><th scope="col">{t["sl_t"]}</th>{head}</tr></thead>'
                     f'<tbody>{rows}</tbody><tfoot><tr><th scope="row">{t["sl_all"]}</th>{foot}</tr></tfoot></table>{ex}</div>')
        slots = (f'<section id="slots"><div><h2>{t["sl_h"]}</h2><p class="slp">{t["sl_p"]}</p></div><fieldset class="want"><legend>{t["sl_tab"]}</legend>{tabs}</fieldset>'
                 f'{body}<p class="note">{t["sl_note"]}</p></section>')
        c0 = sl["tables"][cur]
        tm = lambda q: ("と" if L == "ja" else " and ").join(f"{h}:00" for h, n in zip(sl["hours"], c0["win"][sl["routes"].index(q)]) if n)
        slot_qa = t["a9"].format(y=ent.year, a=tm("1-A"), b=tm("3-A"))

    on = ""
    op = ROOT / "data/online.json"
    o = json.loads(op.read_text("utf-8")) if op.exists() else None
    tbl = rel = ""
    if o and (today - D(o["date"])).days <= 10:
        ms = list(o["days"])
        def cell(m, n):
            c = "none" if n == 0 else "few" if n / o["days"][m] < .5 else "ok"
            return f'<td class="{c}">{t["on_out"] if n == 0 else t["on_d"].format(n=n)}</td>'
        body = "".join(f'<tr><th scope="row"><b>{k}</b> {ROUTES[L].get(k, "")}</th>{"".join(cell(m, v[m]) for m in ms)}</tr>' for k, v in o["routes"].items())
        head = "".join(f'<th>{m if L == "ja" else o["months"][m]}<small>{t["on_all"].format(n=o["days"][m])}</small></th>' for m in ms)
        tbl = (f'<div><table class="online"><thead><tr><th>{t["th"][0]}</th>{head}</tr></thead><tbody>{body}</tbody></table>'
               f'<p class="note">{t["on_note"].format(d=day(D(o["date"]), L), t=o["time"])}</p></div>')
    up_rel = [(D(x[0]), x[1] if L == "ja" else x[2]) for x in cfg["online_release"] if D(x[0]) >= today]
    if up_rel:
        rel = (f'<div class="rel"><h3>{t["rel_h"]}</h3><ul>' + "".join(f'<li><b>{day(a, L)}</b> {t["rel_i"].format(p=b)}</li>' for a, b in up_rel)
               + f'</ul><p class="note">{t["rel_note"]}</p></div>')
    if tbl:
        on = f'<section class="row"><div><h2>{t["on_h"]}</h2><p>{o["lead"][L]}</p>{rel}</div>{tbl}</section>'
    elif rel:
        on = f'<section>{rel}</section>'

    ps = [q for q in cfg["partners"][L] if q["enabled"] and q["url"]]
    plinks = "".join(f'<li><a class="btn" href="{E(q["url"])}" target="_blank" rel="{"sponsored " if q["affiliate"] else ""}noopener">{q["label"]}</a>{f'<img src="{E(q["pixel"])}" width="1" height="1" alt="" style="position:absolute;opacity:0" loading="lazy">' if q.get("pixel") else ""}<p>{q["note"]}</p></li>' for q in ps)
    pr = f'<p class="note">{t["pr"]}</p>' if any(q["affiliate"] for q in ps) else ""

    hours = {}
    for k, v in list(samples.items())[-14:]:
        pts = []
        for r in v:
            if r.get("turns") is not None:
                x = dt.datetime.fromisoformat(r["t"])
                pts.append([round(x.hour + x.minute / 60, 3), min(r["turns"], CAP)])
        if len(pts) > 1 and pts[-1][1] > 0:
            hours[k] = pts
    hr = f'<p>{t["hours_p"]}</p></div><div class="chart" id="hours"></div>' if hours else f'</div><p class="soon">{t["hours_empty"].format(d=day(today, L))}</p>'

    data = {"lang": L, "daily": daily, "hours": hours, "board": board,
            "routes": [{"id": q, "name": ROUTES[L][q], "about": ABOUT[L][q], "a": ATTR[q], "cap": caps.get(q, 0)} for q in ROUTES[L]], "from": (today.replace(year=today.year - 1) if (today.month, today.day) != (2, 29) else today - dt.timedelta(days=365)).isoformat(),
            "to": last, "t": {k: t[k] for k in ("cal_none", "cal_none_p", "cal_sold", "cal_n", "cal_left", "left_mark", "left_all", "left_some", "left_none", "left_sep", "left_at", "left_n", "left_cap", "left_few", "left_out", "left_hour", "left_hit0", "left_no")}}
    cr = " ".join(f'<a href="{E(x["src"])}">{E(x["by"])}</a>（<a href="{x["license_url"]}">{x["license"]}</a>）' if L == "ja" else
                  f'<a href="{E(x["src"])}">{E(x["by"])}</a> (<a href="{x["license_url"]}">{x["license"]}</a>)' for x in cfg["photos"])
    sold = [k for k in days if daily[k] >= CAP]
    f0 = D(days[0])
    # 売り切れが10日以上あった月（直近1年）
    cnt = {}
    for k in sold:
        if D(k) > today - dt.timedelta(days=365):
            cnt[int(k[5:7])] = cnt.get(int(k[5:7]), 0) + 1
    busy = [m for m in sorted(cnt) if cnt[m] >= 10] or sorted(cnt)
    busy = "、".join(f"{m}月" for m in busy) if L == "ja" else ", ".join(MO[m - 1] for m in busy)
    y = f"{f0.year}年{f0.month}月{f0.day}日" if L == "ja" else f"{f0.day} {MO[f0.month-1]} {f0.year}"
    me = "" if L == "ja" else "en/"
    sep = "、" if L == "ja" else ", "
    # 30秒でわかる結論
    sv = [t["sum_v"][0], t["sum_v"][1].format(n=f"{daily[hi]:,}", k=len(full) if L == "ja" else (f"{len(full)} days" if full else "none")), t["sum_v"][2].format(m=busy or "-")]
    summary = f'<dl class="sum"><dt class="h">{t["sum_h"]}</dt>' + "".join(f"<div><dt>{a}</dt><dd>{b}</dd></div>" for a, b in zip(t["sum_k"], sv)) + "</dl>"
    # よくある質問（答えは毎回記録から作る）
    qa = [(t["q1"], t["a1"])]
    timed = [(k, sellout(v)) for k, v in samples.items() if sellout(v)]
    if timed:
        a2 = t["a2_t"].format(x=sep.join(f"{day(D(k), L)} {hm(s_[1])}" for k, s_ in timed[-5:]))
    else:
        s0 = min(samples) if samples else today.isoformat()
        a2 = t["a2_n"].format(s=day(D(s0), L), d=day(D(sold[-1]), L) if sold else "-")
    qa.append((t["q2"], a2 + ("" if L == "ja" else " ") + t["a2_e"].format(m=busy or "-")))
    qa.append((t["q3"], t["a3"].format(y=y, n=len(days), k=len(sold), m=busy or "-")))
    if caps:
        qa.append((t["q4"], t["a4"].format(x=sep.join(f"{q} {ROUTES[L][q]} {caps[q]}" + ("枚" if L == "ja" else "") for q in ROUTES[L] if q in caps))))
    lastb = board[max(board)]["p"][-1] if board else None
    if lastb:
        sold_r = {q: caps.get(q, 0) - n for q, n in zip(ROUTES[L], lastb[2])}
        tot = sum(sold_r.values())
        if tot >= 50:
            q = max(sold_r, key=sold_r.get)
            qa.append((t["q5"], t["a5"].format(d=board[max(board)]["e"], n=f"{tot:,}", k=f"{sold_r[q]:,}", r=q, nm=ROUTES[L][q])))
    if slot_qa:
        qa.append((t["q9"], slot_qa))
    qa.append((t["q6"], t["a6"]))
    if errs:
        qa.append((t["q7"], t["a7"].format(n=len(errs), w=round(w))))
    qa.append((t["q8"], t["a8"]))
    faq = f'<section class="faq" id="faq"><h2>{t["faq_h"]}</h2><div>' + "".join(f"<div><h3>{a}</h3><p>{b}</p></div>" for a, b in qa) + "</div></section>"
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "WebPage", "name": t["title"], "description": t["desc"], "inLanguage": L, "dateModified": now.isoformat(timespec="minutes"),
         "isPartOf": {"@type": "WebSite", "name": "emospot", "url": "https://emospot.com/"},
         "about": {"@type": "TouristAttraction", "name": "Machu Picchu", "sameAs": "https://www.wikidata.org/wiki/Q676203"}},
        {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": a, "acceptedAnswer": {"@type": "Answer", "text": b}} for a, b in qa]},
        {"@type": "Dataset", "name": t["title"], "description": t["jl_desc"], "temporalCoverage": f"{days[0]}/{last}",
         "creator": {"@type": "Organization", "name": "emospot", "url": "https://emospot.com/"},
         "isBasedOn": cfg["official"]["live"], "variableMeasured": ["queue numbers handed out per day", "tickets left per route"]}]}
    if site:
        for g in ld["@graph"][:1]:
            g["url"] = f"{site}/{me}"
        ld["@graph"][2]["distribution"] = {"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": f"{site}/data/daily.json"}
    jsonld = '<script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False).replace("<", "\\u003c") + "</script>"
    canon = "".join([f'<link rel="canonical" href="{site}/{me}">', f'<link rel="alternate" hreflang="ja" href="{site}/">', f'<link rel="alternate" hreflang="en" href="{site}/en/">',
                     f'<link rel="alternate" hreflang="x-default" href="{site}/en/">', f'<meta property="og:url" content="{site}/{me}">', f'<meta property="og:image" content="{site}/img/og.jpg">']) if site else ""

    v = {k: x for k, x in t.items() if isinstance(x, str)}
    v["left_note"] += " " + t["left_note2"] if tbl else ""
    v |= {"slots": slots, "summary": summary, "faq": faq, "jsonld": jsonld, "lang": L, "up": up, "canon": canon, "lead": lead, "h1html": "".join(f"<span>{x}</span>" for x in t["h1"]),
          "other_href": "en/index.html" if L == "ja" else "../index.html", "pct": f"{shown/10:.1f}", "gauge_n": t["gauge"].format(n=f"{shown:,}"), "gauge_text": sub,
          "week": wk, "hours": hr, "forecast": fc, "online": on, "partners": plinks, "prline": pr,
          "cal_text": t["cal_p"].format(y=y, n=len(days), k=len(sold), m=busy or "-"), "keyhtml": "".join(f'<li><i class="c{i}"></i>{x}</li>' for i, x in enumerate(t["keys"])),
          "b2_text": t["b2_p_busy"] if full else t["b2_p"], "buy_url": cfg["official"]["buy"], "live_url": cfg["official"]["live"],
          "credits": cr, "updated": t["upd"].format(a=(now.strftime("%-m/%-d %-H:%M") if L == "ja" else now.strftime("%-d %b, %-H:%M")), b=now.astimezone(JST).strftime("%-m/%-d %-H:%M")),
          "data": json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")}
    out = (ROOT / "template.html").read_text("utf-8")
    for k, x in v.items():
        out = out.replace("{{" + k + "}}", x)
    assert "{{" not in out, out[out.index("{{"):][:40]
    return out


def main():
    cfg = json.loads((ROOT / "config.json").read_text("utf-8"))
    daily = json.loads((ROOT / "data/daily.json").read_text("utf-8"))
    samples = {p.stem: json.loads(p.read_text("utf-8")) for p in sorted((ROOT / "data/samples").glob("*.json"))}
    now = dt.datetime.now(PET)
    daily = {k: v for k, v in sorted(daily.items()) if D(k) < now.date()}
    site = (os.environ.get("SITE_URL") or cfg["site_url"]).rstrip("/")
    dist = ROOT / "dist"
    shutil.rmtree(dist, ignore_errors=True)
    (dist / "en").mkdir(parents=True)
    shutil.copytree(ROOT / "img", dist / "img")
    (dist / "index.html").write_text(page("ja", cfg, daily, samples, now, site), "utf-8")
    (dist / "en/index.html").write_text(page("en", cfg, daily, samples, now, site), "utf-8")
    (dist / "data").mkdir()
    (dist / "data/daily.json").write_text(json.dumps(daily), "utf-8")
    if site:
        lm = now.date().isoformat()
        (dist / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n' + "".join(
            f'<url><loc>{site}/{p}</loc><lastmod>{lm}</lastmod><changefreq>hourly</changefreq><xhtml:link rel="alternate" hreflang="ja" href="{site}/"/><xhtml:link rel="alternate" hreflang="en" href="{site}/en/"/></url>\n' for p in ("", "en/")) + "</urlset>\n", "utf-8")
        (dist / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {site}/sitemap.xml\n", "utf-8")
    print("built", list(daily)[-1], "days", len(daily), "samples", sum(map(len, samples.values())))


if __name__ == "__main__":
    main()
