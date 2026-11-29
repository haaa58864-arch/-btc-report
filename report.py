import os, requests, datetime as dt
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, FancyBboxPatch

def klines():
    for h in ("https://data-api.binance.vision", "https://api.binance.com"):
        try:
            r = requests.get(h + "/api/v3/klines", params={"symbol": "BTCUSDT", "interval": "1h", "limit": 120}, timeout=20)
            r.raise_for_status()
            return r.json()
        except Exception:
            pass
    raise SystemExit("нет данных Binance")

def pivots(v, hi, w=3):
    out = []
    for i in range(w, len(v) - w):
        s = v[i - w:i + w + 1]
        if v[i] == (max(s) if hi else min(s)):
            out.append(v[i])
    return out

def merge(lv, rev):
    res = []
    for x in sorted(lv, reverse=rev):
        if not res or abs(x - res[-1]) / res[-1] > 0.004:
            res.append(x)
    return res

def fmt(x):
    return f"{int(round(x / 10) * 10):,}".replace(",", " ")

k = klines()[-96:]
o = [float(x[1]) for x in k]; h = [float(x[2]) for x in k]
l = [float(x[3]) for x in k]; c = [float(x[4]) for x in k]
price = c[-1]

R = merge([x for x in pivots(h, True) if x > price * 1.002], False)[::-1]
R = sorted(merge([x for x in pivots(h, True) if x > price * 1.002], False))
S = merge([x for x in pivots(l, False) if x < price * 0.998], True)
while len(R) < 2: R.append((R[-1] if R else price) * 1.007)
while len(S) < 2: S.append((S[-1] if S else price) * 0.993)
R1, R2, S1, S2 = R[0], R[1], S[0], S[1]

BG, GR, RD, GD, TX = "#0b0f19", "#2bd4a0", "#ff6b7a", "#f5c26b", "#e6e9f0"
fig = plt.figure(figsize=(10, 10), dpi=128, facecolor=BG)
now = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=3)
fig.text(0.04, 0.945, "BTC / БЛИЖАЙШИЕ 12–24 ЧАСА", color=TX, fontsize=22, fontweight="bold")
fig.text(0.04, 0.915, now.strftime("%d.%m.%Y · %H:%M Минск") + "  |  Binance Spot · BTCUSDT · 1 час", color="#8a93a6", fontsize=10)
fig.text(0.96, 0.94, fmt(price).replace(" ", " ") + " USDT", color=GR, fontsize=20, fontweight="bold", ha="right")
fig.text(0.96, 0.915, "на момент снимка", color="#8a93a6", fontsize=9, ha="right")

ax = fig.add_axes([0.05, 0.32, 0.86, 0.57], facecolor="#000000")
for i in range(len(k)):
    col = GR if c[i] >= o[i] else RD
    ax.vlines(i, l[i], h[i], color=col, lw=1)
    ax.add_patch(Rectangle((i - 0.3, min(o[i], c[i])), 0.6, max(abs(c[i] - o[i]), 1), color=col))
for lv, col in ((R1, GD), (R2, GR), (S1, RD), (S2, RD)):
    ax.axhline(lv, color=col, ls="--", lw=1, alpha=0.8)
    ax.text(len(k) + 0.5, lv, fmt(lv), color=col, fontsize=10, va="center", fontweight="bold")
for lv, col in ((R1, GD), (S1, RD)):
    ax.axhspan(lv * 0.999, lv * 1.001, color=col, alpha=0.18)
ax.axhline(price, color="#ffffff", lw=0.6, alpha=0.5)
ax.set_xlim(0, len(k) + 9)
lo, hi = min(min(l), S2) * 0.998, max(max(h), R2) * 1.002
ax.set_ylim(lo, hi)
ax.set_xticks([]); ax.yaxis.tick_right()
ax.tick_params(colors="#8a93a6", labelsize=8)
ax.grid(color="#1b2233", lw=0.5)
for s in ax.spines.values(): s.set_color("#1b2233")

blocks = [
    (RD, f"ПОКА НИЖЕ {fmt(R1)}", f"Смотрю тест {fmt(S1)},\nзатем — {fmt(S2)}."),
    (GR, f"ЕСЛИ ВЕРНЁМ {fmt(R1)}", f"Час выше + удержание:\nориентир — {fmt(R2)}.\nЗакрепились ниже — отмена."),
    (RD, f"ЕСЛИ ПОТЕРЯЕМ {fmt(S1)}", f"Час ниже + не смогли вернуться\nвыше: следующий ориентир — {fmt(S2)}."),
]
for i, (col, t, b) in enumerate(blocks):
    x = 0.04 + i * 0.32
    fig.add_artist(FancyBboxPatch((x, 0.07), 0.30, 0.21, boxstyle="round,pad=0,rounding_size=0.01",
                   transform=fig.transFigure, facecolor="#111827", edgecolor="#1f2937"))
    fig.text(x + 0.015, 0.25, t, color=col, fontsize=11, fontweight="bold")
    fig.text(x + 0.015, 0.22, b, color=TX, fontsize=9, va="top", linespacing=1.5)
fig.text(0.04, 0.035, "Данные: Binance, часовые свечи. Цены в USDT. Уровни автоматические, не совет.", color="#6b7385", fontsize=8)

fig.savefig("report.png", facecolor=BG)
with open("report.png", "rb") as f:
    requests.post(f"https://api.telegram.org/bot{os.environ['ALERT_BOT_TOKEN']}/sendPhoto",
                  data={"chat_id": os.environ["CHAT_ID"]}, files={"photo": f}, timeout=30)
