import json
import os
import time

import io
from datetime import datetime, timedelta

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle
import requests

BASE = "https://fapi.binance.com"
TOKEN = os.environ["TG_TOKEN"]
CHAT = os.environ["TG_CHAT"]
STATE = "state.json"
MANUAL = os.environ.get("MANUAL") == "1"
COOLDOWN = 30 * 60  # сек, повтор по одной монете не чаще

# фильтры
VOL_1D_MIN = 20_000_000
CHG_1H_MAX = 15
RVOL_MIN = 1.5
VLT_15M_MAX = 3
OI_CHG_5M_MIN = 1


def get(path, **params):
    r = requests.get(BASE + path, params=params, timeout=15)
    r.raise_for_status()
    return r.json()


def fmt(x):
    s = "+" if x >= 0 else "-"
    x = abs(x)
    if x >= 1e6:
        return f"{s}${x / 1e6:.2f}M"
    if x >= 1e3:
        return f"{s}${x / 1e3:.2f}K"
    return f"{s}${x:.0f}"


BG, PANEL, GREEN, RED, TXT, DIM = "#0b0f19", "#121826", "#26d6a0", "#ff6b7a", "#e6e9f5", "#8a93a8"


def make_image(sym, res):
    k = get("/fapi/v1/klines", symbol=sym, interval="1h", limit=96)
    fig = plt.figure(figsize=(12.8, 12.8), dpi=100, facecolor=BG)
    up = res["d5"] > 0
    col = GREEN if up else RED
    tz = datetime.utcnow() + timedelta(hours=3)
    fig.text(0.04, 0.95, f"{sym} / VOL \u0394", color=TXT, fontsize=30, fontweight="bold")
    fig.text(0.04, 0.92, f"{tz:%d.%m.%Y \u00b7 %H:%M} \u00b7 Binance Futures \u00b7 1 \u0447\u0430\u0441",
             color=DIM, fontsize=12)
    fig.text(0.96, 0.95, f"{float(k[-1][4]):g} USDT", color=col, fontsize=30, fontweight="bold", ha="right")
    fig.text(0.96, 0.92, "\u043d\u0430 \u043c\u043e\u043c\u0435\u043d\u0442 \u0441\u043d\u0438\u043c\u043a\u0430", color=DIM, fontsize=12, ha="right")

    ax = fig.add_axes([0.05, 0.32, 0.9, 0.57], facecolor="#000000")
    for i, x in enumerate(k):
        o, h, l, c = (float(x[1]), float(x[2]), float(x[3]), float(x[4]))
        cc = GREEN if c >= o else RED
        ax.plot([i, i], [l, h], color=cc, lw=1)
        ax.add_patch(Rectangle((i - 0.3, min(o, c)), 0.6, max(abs(c - o), 1e-12), color=cc))
    ax.set_xlim(-1, len(k) + 1)
    ax.yaxis.tick_right()
    ax.tick_params(colors=DIM, labelsize=10)
    ax.set_xticks([])
    ax.grid(axis="y", color="#1a1f2b", lw=0.6)
    for sp in ax.spines.values():
        sp.set_color("#1a2030")

    cards = [
        ("VOL \u0394 5M", fmt(res["d5"]), col),
        ("VOL \u0394 15M", fmt(res["d15"]), col),
        ("\u0424\u0418\u041b\u042c\u0422\u0420\u042b",
         f"CHG 1h {res['chg']:.2f}%\nRVOL {res['rvol']:.2f}\nVlt 15m {res['vlt']:.2f}\nOI 5m {res['oi']:.2f}%", TXT),
    ]
    for j, (t, v, c) in enumerate(cards):
        x0 = 0.04 + j * 0.3225
        fig.patches.append(FancyBboxPatch((x0, 0.06), 0.3, 0.2, boxstyle="round,pad=0,rounding_size=0.01",
                                          transform=fig.transFigure, facecolor=PANEL, edgecolor="#1f2a3d"))
        fig.text(x0 + 0.02, 0.225, t, color=c if j < 2 else DIM, fontsize=15, fontweight="bold")
        fig.text(x0 + 0.02, 0.17 if j < 2 else 0.19, v, color=c, fontsize=26 if j < 2 else 15,
                 fontweight="bold" if j < 2 else "normal", va="top", linespacing=1.6)
    fig.text(0.04, 0.025, "\u0414\u0430\u043d\u043d\u044b\u0435: Binance. \u0421\u0438\u0433\u043d\u0430\u043b\u044b \u0430\u0432\u0442\u043e\u043c\u0430\u0442\u0438\u0447\u0435\u0441\u043a\u0438\u0435, \u043d\u0435 \u0441\u043e\u0432\u0435\u0442.",
             color="#5d667c", fontsize=11)
    buf = io.BytesIO()
    fig.savefig(buf, format="png", facecolor=BG)
    plt.close(fig)
    buf.seek(0)
    return buf


def tg(method, **kw):
    return requests.post(f"https://api.telegram.org/bot{TOKEN}/{method}", timeout=30, **kw)


def check(sym):
    k = get("/fapi/v1/klines", symbol=sym, interval="5m", limit=300)[:-1]  # только закрытые
    if len(k) < 100:
        return None
    close = [float(x[4]) for x in k]
    high = [float(x[2]) for x in k]
    low = [float(x[3]) for x in k]
    qv = [float(x[7]) for x in k]
    tb = [float(x[10]) for x in k]  # taker buy quote volume
    delta = [2 * b - v for b, v in zip(tb, qv)]

    chg_1h = (close[-1] / close[-13] - 1) * 100
    if chg_1h >= CHG_1H_MAX:
        return None

    vlt_15m = (max(high[-3:]) / min(low[-3:]) - 1) * 100
    if vlt_15m >= VLT_15M_MAX:
        return None

    # RVOL: объём последнего часа / средний часовой объём за предыдущие ~23ч
    last_h = sum(qv[-12:])
    prev = qv[:-12]
    n = len(prev) // 12
    avg_h = sum(prev[-n * 12:]) / n
    rvol = last_h / avg_h if avg_h else 0
    if rvol <= RVOL_MIN:
        return None

    d5 = delta[-1]
    d15 = sum(delta[-3:])
    if not ((d5 > 0 and d15 > 0) or (d5 < 0 and d15 < 0)):
        return None

    oi = get("/futures/data/openInterestHist", symbol=sym, period="5m", limit=2)
    if len(oi) < 2:
        return None
    oi_chg = (float(oi[-1]["sumOpenInterest"]) / float(oi[-2]["sumOpenInterest"]) - 1) * 100
    if oi_chg <= OI_CHG_5M_MIN:
        return None

    return dict(d5=d5, d15=d15, chg=chg_1h, rvol=rvol, vlt=vlt_15m, oi=oi_chg)


def main():
    try:
        state = json.load(open(STATE))
    except Exception:
        state = {}
    now = time.time()

    tickers = get("/fapi/v1/ticker/24hr")
    syms = [
        t["symbol"] for t in tickers
        if t["symbol"].endswith("USDT") and float(t["quoteVolume"]) > VOL_1D_MIN
    ]

    found = 0
    for sym in syms:
        if not MANUAL and now - state.get(sym, 0) < COOLDOWN:
            continue
        try:
            res = check(sym)
        except Exception as e:
            print(sym, "err", e)
            continue
        if not res:
            continue
        found += 1
        caption = f"{'🟢' if res['d5'] > 0 else '🔴'} {sym}"
        try:
            img = make_image(sym, res)
            tg("sendPhoto", data={"chat_id": CHAT, "caption": caption}, files={"photo": ("a.png", img)})
        except Exception as e:
            print(sym, "img err", e)
            tg("sendMessage", data={"chat_id": CHAT, "text": caption})
        state[sym] = now
    if MANUAL and not found:
        tg("sendMessage", data={"chat_id": CHAT, "text": "Совпадений сейчас нет"})

    json.dump(state, open(STATE, "w"))


if __name__ == "__main__":
    main()
