# マチュピチュのチケット売れ行き記録

ペルー文化省の公式サイト TuBoleto が公開している「現地販売1,000枚」の数字を、販売時間中に自動で記録して公開するサイト（emospot）。

- `scripts/collect.py` 公式の残数ページを1回開いて `data/samples/日付.json` に1件足す。終わった日の合計は `data/daily.json`
- `build.py` 記録から `dist/index.html` を作る（標準ライブラリのみ）
- `.github/workflows/record.yml` 1回起動すると現地23時まで記録し続ける（`scripts/record.sh`）
- `.github/workflows/publish.yml` 記録や変更のたびにサイトを作って公開
- `config.json` 予約サイトのリンク、ハイシーズンの日付、2027年分の発売日
- `data/online.json` オンライン販売の空き日数。手で確認した値。10日たつと画面から自動で消える

## アフィリエイトリンクに替える
`config.json` の `partners` で `url` を自分のリンクにし、`affiliate` を `true` にする。「広告」の表記と `rel="sponsored"` は自動で付く。

## サブドメインで公開する（例 machupicchu.emospot.com）
1. DNS に CNAME を追加：`machupicchu` → `risuke777.github.io`
2. Settings → Pages → Custom domain に `machupicchu.emospot.com`、確認後に Enforce HTTPS
3. Settings → Secrets and variables → Actions → Variables に `SITE_URL` = `https://machupicchu.emospot.com`

## 予測の決まり
直近7日の平均に、過去の外れ幅（5日に4日が収まる幅）を付けるだけ。定員5,600人の時期、年末年始、直近7日に900枚を超えた日があるときは出さない。

## 入場時間の表
`data/slots.json` は文化省決議の別表（RM 285-2025-MC、RM 408-2026-MC）を手で写したもの。毎年10月末ごろに翌年分が出たら足す。
