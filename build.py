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
    plinks = "".join(f'<li><a class="btn" href="{E(q["url"])}" target="_blank" rel="{"sponsored " if q["affiliate"] else ""}noopener">{q["label"]}</a><p>{q["note"]}</p></li>' for q in ps)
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
    data = {"lang": L, "daily": daily, "hours": hours, "board": board,
            "routes": [{"id": q, "name": ROUTES[L][q], "about": ABOUT[L][q], "a": ATTR[q], "cap": caps.get(q, 0)} for q in ROUTES[L]], "from": (today.replace(year=today.year - 1) if (today.month, today.day) != (2, 29) else today - dt.timedelta(days=365)).isoformat(),
            "to": last, "t": {k: t[k] for k in ("cal_none", "cal_none_p", "cal_sold", "cal_n", "cal_left", "left_mark", "left_all", "left_some", "left_none", "left_sep", "left_at", "left_n", "left_cap", "left_few", "left_out", "left_hour", "left_hit0", "left_no")}}
    cr = " ".join(f'<a href="{E(x["src"])}">{E(x["by"])}</a>（<a href="{x["license_url"]}">{x["license"]}</a>）' if L == "ja" else
                  f'<a href="{E(x["src"])}">{E(x["by"])}</a> (<a href="{x["license_url"]}">{x["license"]}</a>)' for x in cfg["photos"])
    me = "" if L == "ja" else "en/"
    canon = "".join([f'<link rel="canonical" href="{site}/{me}">', f'<link rel="alternate" hreflang="ja" href="{site}/">', f'<link rel="alternate" hreflang="en" href="{site}/en/">',
                     f'<link rel="alternate" hreflang="x-default" href="{site}/en/">', f'<meta property="og:url" content="{site}/{me}">', f'<meta property="og:image" content="{site}/img/og.jpg">']) if site else ""

    v = {k: x for k, x in t.items() if isinstance(x, str)}
    v["left_note"] += " " + t["left_note2"] if tbl else ""
    v |= {"lang": L, "up": up, "canon": canon, "lead": lead, "h1html": "".join(f"<span>{x}</span>" for x in t["h1"]),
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
    print("built", list(daily)[-1], "days", len(daily), "samples", sum(map(len, samples.values())))


if __name__ == "__main__":
    main()
