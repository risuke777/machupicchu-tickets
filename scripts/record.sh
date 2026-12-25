#!/usr/bin/env bash
# 現地5:55〜23:00のあいだ、公式の残数を記録して公開する。最初の3時間は5分おき、以降は10分おき。
set -u
git config user.name "github-actions[bot]"
git config user.email "41898282+github-actions[bot]@users.noreply.github.com"
started=$(date +%s)
mins() { echo $((10#$(date +%H) * 60 + 10#$(date +%M))); }

miss=0
once() {
  if python scripts/collect.py; then miss=0; else
    miss=$((miss + 1)); echo "今回は読めませんでした（連続${miss}回）"
    # 続けて読めないときは失敗で終わる。GitHubから本人にメールが届く
    [ "$miss" -ge 12 ] && { echo "::error::公式ページを12回続けて読めませんでした"; exit 1; }
  fi
  git add data
  git diff --cached --quiet && return
  git commit -qm "data: $(date -u +%FT%H:%MZ)"
  for _ in 1 2 3; do git pull -q --rebase origin main && git push -q origin HEAD:main && break; sleep 5; done
  gh workflow run publish.yml --ref main || true
}

now=$(mins)
if [ "$now" -ge 1380 ] || [ "$now" -lt 60 ]; then once; exit 0; fi
# GitHubの定時起動は1〜3時間遅れるので、01:00以降に起動した回は終了せず、売り始めまで待つ
[ "$now" -lt 290 ] && once
while [ "$(mins)" -lt 355 ]; do sleep 60; done
while [ "$(mins)" -lt 1380 ]; do
  once
  if [ $(($(date +%s) - started)) -gt 20100 ]; then # 1回の上限(6時間)の前に次へ引き継ぐ
    gh workflow run record.yml --ref main
    exit 0
  fi
  step=10; [ "$(mins)" -lt 540 ] && step=5
  sleep $((step * 60 - $(date +%s) % (step * 60) + 5))
done
once
# 朝の起動が遅れて売り始めを取りこぼした日は、失敗扱いにしてメールで知らせる
python - <<'PY'
import datetime as dt, json, pathlib, sys
p = pathlib.Path(f"data/samples/{dt.datetime.now(dt.timezone(dt.timedelta(hours=-5))).date()}.json")
t = [r["t"][11:16] for r in json.loads(p.read_text())] if p.exists() else []
first = next((x for x in t if x >= "06:00"), None)
if first is None or first > "07:00":
    sys.exit(f"::error::今日の最初の記録が {first} でした。朝の自動起動が遅れています")
PY
