import os, time, json, subprocess, requests

T = os.environ["ALERT_BOT_TOKEN"]
CHAT = str(os.environ["CHAT_ID"])
API = f"https://api.telegram.org/bot{T}/"
KB = {"keyboard": [[{"text": "📊 BTC отчёт"}, {"text": "🔎 Скан VOL Δ"}]], "resize_keyboard": True, "is_persistent": True}

def send(t):
    requests.post(API + "sendMessage", data={"chat_id": CHAT, "text": t, "reply_markup": json.dumps(KB)}, timeout=20)

offset = None
end = time.time() + 270
while time.time() < end:
    try:
        r = requests.get(API + "getUpdates", params={"timeout": 20, "offset": offset}, timeout=30).json()
    except Exception:
        time.sleep(3)
        continue
    for u in r.get("result", []):
        offset = u["update_id"] + 1
        m = u.get("message") or {}
        if str(m.get("chat", {}).get("id")) != CHAT:
            continue
        txt = m.get("text", "")
        if "BTC" in txt or txt.startswith("/btc"):
            subprocess.run(["python", "report.py"])
        elif "Скан" in txt or txt.startswith("/scan"):
            subprocess.run(["python", "voldelta_alert.py"], env={**os.environ, "MANUAL": "1", "TG_TOKEN": T, "TG_CHAT": CHAT})
        elif txt.startswith("/start"):
            send("Кнопка включена")

if offset:
    requests.get(API + "getUpdates", params={"offset": offset}, timeout=20)
    
