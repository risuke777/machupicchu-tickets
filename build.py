"""data/ の記録から dist/index.html を作る。標準ライブラリだけで動く。"""
import datetime as dt
import html
import json
import os
import pathlib
import statistics as st

ROOT = pathlib.Path(__file__).resolve().parent
PET = dt.timezone(dt.timedelta(hours=-5))
JST = dt.timezone(dt.timedelta(hours=9))
CAP = 1000
WD = "月火水木金土日"
D = dt.date.fromisoformat
ROUTES = {
    "1-A": "マチュピチュ山", "1-B": "上のテラス", "2-A": "クラシック",
    "2-B": "下のテラス", "3-A": "ワイナピチュ山", "3-B": "王族エリア",
}


def md(d, wd=True):
    return f"{d.month}/{d.day}" + (f"（{WD[d.weekday()]}）" if wd else "")


def hm(iso, tz=PET):
    return dt.datetime.fromisoformat(iso).astimezone(tz).strftime("%-H:%M")


def mountain(sold):
    """1マス=1枚。ワイナピチュの稜線の形に1,000マスを積み、売れた枚数だけ下から塗る。"""
    prof = [(0, 9), (5, 11), (10, 9), (15, 10), (21, 8), (27, 9), (32, 13), (36, 21), (40, 31), (43, 35),
            (45, 34), (48, 28), (52, 20), (56, 15), (61, 13), (66, 10), (71, 8)]
    n = 72

    def h(x):
        for (a, p), (b, q) in zip(prof, prof[1:]):
            if a <= x <= b:
                return p + (q - p) * (x - a) / (b - a)
    base = [h(x) for x in range(n)]
    lo, hi = 0.1, 3
    for _ in range(60):
        k = (lo + hi) / 2
        lo, hi = (k, hi) if sum(round(v * k) for v in base) < CAP else (lo, k)
    cols = [round(v * hi) for v in base]
    extra, i = sum(cols) - CAP, 0
    while extra > 0:
        if cols[i % n] > 3:
            cols[i % n] -= 1
            extra -= 1
        i += 7
    top = max(cols)
    cells = sorted(((y, x) for x in range(n) for y in range(cols[x])))
    assert len(cells) == CAP

    def path(cs):
        return "".join(f"M{x*10+1} {(top-1-y)*10+1}h8v8h-8z" for y, x in cs)
    return (f'<svg viewBox="0 0 {n*10} {top*10}" role="img" aria-label="1,000枚のうち{sold}枚分を塗った山の図">'
            f'<path class="left" d="{path(cells[sold:])}"/><path class="sold" d="{path(cells[:sold])}"/></svg>')


def in_high(entry, cfg):
    return any(D(a) <= entry <= D(b) for a, b in cfg["high_season_entry"])


def holiday(sale):
    return (sale.month, sale.day) >= (12, 24) or (sale.month, sale.day) <= (1, 5)


def forecastable(sale, daily, cfg):
    prev = [daily.get((sale - dt.timedelta(days=i)).isoformat()) for i in range(1, 8)]
    if None in prev:
        return None, "直近7日の記録がそろっていないため"
    if in_high(sale + dt.timedelta(days=1), cfg):
        return None, "定員が5,600人に増えるハイシーズンのため"
    if holiday(sale):
        return None, "年末年始のため"
    if max(prev) >= 900:
        return None, "直近に900枚を超えた日があり、上限の1,000枚に近いため"
    return st.mean(prev), ""


def backtest(daily, cfg):
    errs = []
    for k, v in daily.items():
        p, _ = forecastable(D(k), {a: b for a, b in daily.items() if a < k}, cfg)
        if p:
            errs.append(abs(v - p))
    errs.sort()
    return errs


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


def main():
    cfg = json.loads((ROOT / "config.json").read_text("utf-8"))
    daily = json.loads((ROOT / "data/daily.json").read_text("utf-8"))
    samples = {p.stem: json.loads(p.read_text("utf-8")) for p in sorted((ROOT / "data/samples").glob("*.json"))}
    now = dt.datetime.now(PET)
    today = now.date()
    daily = {k: v for k, v in daily.items() if D(k) < today}
    days = sorted(daily)
    last = days[-1]
    week = days[-7:]
    today_rows = [r for r in samples.get(today.isoformat(), []) if r.get("turns") is not None]
    live = bool(today_rows and today_rows[-1]["turns"] > 0)
    shown = today_rows[-1]["turns"] if live else daily[last]
    shown = min(shown, CAP)

    sold_days = [k for k in week if daily[k] >= CAP]
    hi = max(week, key=lambda k: daily[k])
    if sold_days:
        lead = f"直近1週間で1,000枚すべて出たのは{len(sold_days)}日でした。"
    else:
        lead = f"直近1週間は、1日も売り切れていません。いちばん多かった{md(D(hi))}でも{daily[hi]}枚です。"
    if live:
        r = today_rows[-1]
        cap_txt = f"今日{md(today)}は、現地{hm(r['t'])}（日本{hm(r['t'], JST)}）までに{r['turns']:,}枚。残り{max(0, CAP-r['turns']):,}枚。"
    else:
        cap_txt = f"{md(D(last))}の最終は{daily[last]:,}枚。1マスが1枚です。"

    # 1週間
    wk = ""
    for k in reversed(week):
        d, v = D(k), daily[k]
        s = sellout(samples.get(k, []))
        if v < CAP:
            t = "売り切れず"
        elif s:
            t = (f"{hm(s[0])}〜" if s[0] else "") + f"{hm(s[1])}に完売"
        else:
            t = "完売（時刻は記録なし）"
        wk += (f'<li><span class="d">{md(d)}</span><span class="track"><i class="{"full" if v >= CAP else ""}" style="width:{min(v, CAP)/10}%"></i></span>'
               f'<b>{v:,}</b><span class="t">{t}</span></li>')

    # 見込み
    target = today if not (today_rows and today_rows[-1]["turns"] >= CAP) else today + dt.timedelta(days=1)
    p, why = forecastable(target, daily, cfg)
    errs = backtest(daily, cfg)
    band = errs[int(len(errs) * .8)] if errs else 0
    hit = len(errs)
    if p:
        lo, up = max(0, round((p - band) / 10) * 10), min(CAP, round((p + band) / 10) * 10)
        fc = (f'<p class="big">{md(target)}は{lo}〜{up}枚</p><p>直近7日の平均{round(p)}枚をもとにした見込みです。'
              f'同じ計算を過去{hit}日分に当てはめると、5日に4日は実際の枚数が平均±{round(band)}枚に収まりました。</p>')
    else:
        fc = f'<p class="big">{md(target)}は予測しません</p><p>{why}です。</p>'

    # ルート別
    rt = ""
    flat = [r for k in samples for r in samples[k] if r.get("routes")]
    if flat:
        r = flat[-1]
        rows = "".join(f'<tr><th scope="row">{k}<small>{ROUTES.get(k, "")}</small></th><td>{c}</td><td>{c-a}</td><td><b>{a if a else "完売"}</b></td></tr>'
                       for k, (c, a) in sorted(r["routes"].items()))
        e = md(D(r["entry"])) + "入場分" if r.get("entry") else ""
        rt = (f'<section><h2>ルート別の残り</h2><p>{e}。現地{hm(r["t"])}（日本{hm(r["t"], JST)}）の時点。</p>'
              f'<table><thead><tr><th>ルート</th><th>定員</th><th>販売済み</th><th>残り</th></tr></thead><tbody>{rows}</tbody></table></section>')

    # オンライン
    on = ""
    op = ROOT / "data/online.json"
    if op.exists():
        o = json.loads(op.read_text("utf-8"))
        if (today - D(o["date"])).days <= 10:
            ms = list(next(iter(o["routes"].values())))
            def cell(m, n):
                tot = o["days"][m]
                c = "none" if n == 0 else "few" if n / tot < .5 else "ok"
                return f'<td class="{c}">{"売り切れ" if n == 0 else f"{n}日"}</td>'
            rows = "".join(f'<tr><th scope="row">{k}<small>{ROUTES.get(k, "")}</small></th>' + "".join(cell(m, v[m]) for m in ms) + "</tr>" for k, v in o["routes"].items())
            head = "".join(f"<th>{m}<small>全{o['days'][m]}日</small></th>" for m in ms)
            on = (f'<section><h2>オンラインで買える日は、あと何日あるか</h2><p>{html.escape(o["lead"])}</p>'
                  f'<div class="scroll"><table class="online"><thead><tr><th>ルート</th>{head}</tr></thead><tbody>{rows}</tbody></table></div>'
                  f'<p class="note">{md(D(o["date"]))}の日本時間{o["time"]}に、公式サイトのカレンダーで選べた日数。自動更新ではありません。</p></section>')
    rel = [(D(a), b) for a, b in cfg["online_release"] if D(a) >= today]
    if rel:
        on = on.replace("</section>", '<h3>これから売り出す2027年分</h3><ul class="rel">' + "".join(
            f"<li><b>{md(a)}</b><span>{b}の入場分</span></li>" for a, b in rel) +
            '</ul><p class="note">発売は現地12:00、日本時間では翌日の2:00です。</p></section>')

    # 予約サイト
    ps = [p for p in cfg["partners"] if p["enabled"] and p["url"]]
    pr = any(p["affiliate"] for p in ps)
    plinks = "".join(f'<li><a class="btn" href="{html.escape(p["url"])}" target="_blank" rel="{"sponsored " if p["affiliate"] else ""}noopener">{p["label"]}</a><p>{p["note"]}</p></li>' for p in ps)

    charts = {
        "year": [[k, daily[k]] for k in days[-365:]],
        "hours": {k: [[(lambda x: x.hour + x.minute / 60)(dt.datetime.fromisoformat(r["t"])), min(r["turns"], CAP)] for r in v if r.get("turns") is not None]
                  for k, v in list(samples.items())[-14:]},
        "today": today.isoformat(),
    }
    charts["hours"] = {k: v for k, v in charts["hours"].items() if len(v) > 1 and v[-1][1] > 0}
    if charts["hours"]:
        hours = '<p>線が早く1,000に届いた日ほど、早く売り切れています。太い線がいちばん新しい日です。</p><div class="chart" id="hours"></div>'
    else:
        hours = f'<p class="empty">時刻ごとの記録は{md(today)}の販売分から始まります。現地6:00（日本20:00）に販売が始まると、ここに線が伸びていきます。</p>'
    ystat = [k for k in days[-365:] if daily[k] >= CAP]

    site = (os.environ.get("SITE_URL") or cfg["site_url"]).rstrip("/")
    v = {
        "LEAD": lead, "CAPTION": cap_txt, "MOUNTAIN": mountain(shown), "WEEK": wk, "FORECAST": fc, "ROUTES": rt, "ONLINE": on,
        "HOURS": hours, "PARTNERS": plinks, "PR": '<p class="pr">広告：この下のリンクにはアフィリエイト広告を含みます。</p>' if pr else "",
        "YEARLEAD": f"{D(days[-365:][0]).year}年{D(days[-365:][0]).month}月{D(days[-365:][0]).day}日からの{len(days[-365:])}日間で、1,000枚すべて出たのは{len(ystat)}日です。",
        "UPDATED": f"{now.strftime('%-m/%-d %-H:%M')}（日本 {now.astimezone(JST).strftime('%-m/%-d %-H:%M')}）",
        "BUY": cfg["official"]["buy"], "LIVE": cfg["official"]["live"],
        "DESC": lead, "CANON": f'<link rel="canonical" href="{site}/"><meta property="og:url" content="{site}/">' if site else "",
        "DATA": json.dumps(charts, separators=(",", ":")).replace("<", "\\u003c"),
    }
    out = (ROOT / "template.html").read_text("utf-8")
    for k, x in v.items():
        out = out.replace("{{" + k + "}}", x)
    assert "{{" not in out, out[out.index("{{"):][:40]
    (ROOT / "dist").mkdir(exist_ok=True)
    (ROOT / "dist/index.html").write_text(out, "utf-8")
    (ROOT / "dist/daily.json").write_text(json.dumps(daily), "utf-8")
    host = site.split("//")[-1]
    if host and "/" not in host and not host.endswith("github.io"):
        (ROOT / "dist/CNAME").write_text(host + "\n")
    print("built", last, daily[last], "forecast", target, p, "band", band, "n", hit)


if __name__ == "__main__":
    main()
