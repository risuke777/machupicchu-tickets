"""公式の残数表示ページを1回開いて、現地販売1,000枚の状況を1件記録する。

見ているのは誰でも見られる公式ページだけ。
  https://tuboleto.cultura.pe/disponibilidad/llaqta_machupicchu
ページが開けないときは、同じページが使っている「整理券の配布数」だけを記録する。
"""
import datetime as dt
import json
import pathlib
import re
import sys
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
PAGE = "https://tuboleto.cultura.pe/disponibilidad/llaqta_machupicchu"
TURNS = "https://api-tuboleto.cultura.pe/recaudador/ticket/tickets-por-fecha/"
PET = dt.timezone(dt.timedelta(hours=-5))
UA = "Mozilla/5.0 (compatible; emospot-machupicchu-tickets/1.0; +https://emospot.com)"


def turns_for(day):
    req = urllib.request.Request(TURNS + day.isoformat(), headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    n = body["totalticket"]
    if not isinstance(n, int) or not 0 <= n <= 5000:
        raise ValueError(f"unexpected count: {body}")
    return n


def parse_page(text):
    """画面の文字から、入場日・ルート別の定員と残りを読む。"""
    text = re.sub(r"\s+", " ", text)
    m = re.search(r"(\d{2})/(\d{2})/(\d{4})", text)
    entry = f"{m[3]}-{m[2]}-{m[1]}" if m else None
    routes = {}
    for r in re.finditer(r"Ruta (\d-[A-D]):.*?(\d+) ?AFORO ?(\d+) ?VENDIDOS ?(\d+) ?DISPONIBLES", text):
        cap, sold, left = int(r[2]), int(r[3]), int(r[4])
        if cap == sold + left:
            routes[r[1]] = [cap, left]
    return entry, routes


def read_page():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        try:
            page = b.new_page(locale="es-PE", timezone_id="America/Lima")
            page.goto(PAGE, wait_until="domcontentloaded", timeout=60000)
            page.locator("main", has_text="DISPONIBLES").first.wait_for(timeout=45000)
            text = ""
            for _ in range(8):  # 数字は画面の枠より少し遅れて入る
                page.wait_for_timeout(2500)
                text = page.locator("main").first.text_content() or ""
                entry, routes = parse_page(text)
                if len(routes) >= 6:
                    return entry, routes
            print("page text:", re.sub(r"\s+", " ", text)[:700], file=sys.stderr)
            return parse_page(text)
        finally:
            b.close()


def load(path, default):
    return json.loads(path.read_text("utf-8")) if path.exists() else default


def save(path, obj, **kw):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, **kw) + "\n", "utf-8")


def main():
    now = dt.datetime.now(PET)
    today = now.date()
    daily = load(DATA / "daily.json", {})

    # 終わった日の最終値（直近3日と、記録の抜け）を入れ直す
    for back in range(1, 11):
        d = today - dt.timedelta(days=back)
        if back <= 2 or d.isoformat() not in daily:
            try:
                daily[d.isoformat()] = turns_for(d)
                time.sleep(1)
            except Exception as e:
                print("daily", d, e, file=sys.stderr)
    save(DATA / "daily.json", dict(sorted(daily.items())), indent=0)

    sample = {"t": now.replace(microsecond=0).isoformat()}
    try:
        sample["turns"] = turns_for(today)
    except Exception as e:
        print("turns", e, file=sys.stderr)
    try:
        entry, routes = read_page()
        if routes:
            sample["entry"], sample["routes"] = entry, routes
    except Exception as e:
        print("page", e, file=sys.stderr)

    if "turns" not in sample and "routes" not in sample:
        sys.exit("公式ページから何も読めませんでした")
    path = DATA / "samples" / f"{today}.json"
    rows = load(path, [])
    rows.append(sample)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("[\n" + ",\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n]\n", "utf-8")
    print(sample)


if __name__ == "__main__":
    main()
