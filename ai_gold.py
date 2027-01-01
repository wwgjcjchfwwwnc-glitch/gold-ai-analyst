import os
import time
import json
import urllib.parse
import requests

OPENROUTER_KEY = os.environ.get("OPENROUTER_KEY", "").strip()
TELEGRAM_TOKEN = os.environ.get("TG_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TG_CHAT_ID", "").strip()

def get_market_snapshot():
    def fetch(sym):
        p1 = "https" + "://"
        p2 = "query1." + "finance." + "yahoo." + "com"
        p3 = "/v8/finance/chart/" + sym + "?interval=15m&range=5d"
        url = p1 + p2 + p3
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        }
        try:
            res = requests.get(url, headers=headers, timeout=15).json()
            result = res.get("chart", {}).get("result")
            if not result or "timestamp" not in result[0]:
                print(f"تحذير: لم ترجع بيانات صالحة للرمز {sym}")
                return []
            r = result[0]
            ts = r["timestamp"]
            q = r["indicators"]["quote"][0]
            bars = []
            for i in range(len(ts)):
                if q["open"][i] is not None and q["close"][i] is not None:
                    bars.append({
                        "t": time.strftime('%H:%M', time.gmtime(ts[i])),
                        "o": round(q["open"][i], 2),
                        "h": round(q["high"][i], 2),
                        "l": round(q["low"][i], 2),
                        "c": round(q["close"][i], 2),
                        "v": q["volume"][i] or 0
                    })
            return bars
        except Exception as e:
            print(f"خطأ في جلب {sym}: {e}")
            return []

    gold = fetch("GC=F")[-20:]
    dxy = fetch("DX-Y.NYB")[-5:]
    tnx = fetch("%5ETNX")[-5:]

    news_list = []
    try:
        n_url = "https" + "://nfs.faireconomy." + "media/ff_calendar_thisweek.json"
        cal = requests.get(n_url, timeout=10).json()
        for ev in cal:
            if ev.get("country") == "USD" and ev.get("impact") in ["High", "Medium"]:
                news_list.append(f"{ev.get('title')} (Forecast: {ev.get('forecast')}, Actual: {ev.get('actual')})")
    except Exception:
        pass

    return gold, dxy, tnx, news_list[:8]

def ask_ai_analyst(gold, dxy, tnx, news):
    prompt = f"""
أنت محلل مؤسساتي خبير ومدير صندوق تحوط متخصص في تداول الذهب (XAUUSD / GC=F).
قم بتحليل بيانات السوق الحالية بدقة متناهية وفق مدارس السيولة (SMC/ICT)، تدفق الأوامر، والارتباطات الاقتصادية:

1. آخر 15 شمعة للذهب (15 دقيقة): {json.dumps(gold[-15:])}
2. حركة مؤشر الدولار الأمريكي (DXY): {json.dumps(dxy)}
3. عوائد السندات الأمريكية 10 سنوات (US10Y): {json.dumps(tnx)}
4. الأجندة الاقتصادية الأمريكية: {json.dumps(news, ensure_ascii=False)}

المطلوب منك:
- ابحث عن مناطق سحب السيولة (Liquidity Sweeps)، فجوات القيمة العادلة (FVG)، وتوافق الدولار والسندات.
- لا تعطِ صفقة إلا إذا كانت هناك فرصة عالية الاحتمالية ومكتملة الشروط، وإلا اجعل القرار WAIT.
- أجب بصيغة JSON فقط وبشكل صارم دون أي نص إضافي خارج القوسين، وفق هذا الهيكل:
{{
  "decision": "BUY أو SELL أو WAIT",
  "confidence": "نسبة الثقة من 100%",
  "entry": 0.0,
  "sl": 0.0,
  "tp": 0.0,
  "reason": "شرح مختصر ومقنع باللغة العربية لسبب القرار بناءً على السيولة والأخبار"
}}
"""
    p1 = "https" + "://openrouter." + "ai/api/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {OPENROUTER_KEY}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": "openrouter/free",
        "messages": [{"role": "user", "content": prompt}]
    }
    try:
        res = requests.post(p1, headers=headers, json=payload, timeout=30).json()
        if "choices" not in res:
            print("استجابة OpenRouter:", json.dumps(res, ensure_ascii=False))
            return {"decision": "WAIT", "reason": "تعذر التحليل من الواجهة"}
        text_reply = res["choices"][0]["message"]["content"].strip()
        if "```json" in text_reply:
            text_reply = text_reply.split("```json")[1].split("```")[0].strip()
        elif "```" in text_reply:
            text_reply = text_reply.split("```")[1].split("```")[0].strip()
        return json.loads(text_reply)
    except Exception as e:
        print("خطأ في قراءة رد الذكاء الاصطناعي:", e)
        return {"decision": "WAIT", "reason": "تعذر قراءة صيغة الرد"}

def send_ai_report(analysis, gold_bars):
    tg_base = "https" + "://api." + "telegram." + "org/bot" + TELEGRAM_TOKEN
    
    if analysis.get("decision") not in ["BUY", "SELL"]:
        wait_msg = (
            f"⏳ *تحديث المحلل الذكي للذهب (وضع المراقبة)*\n\n"
            f"• *القرار الحالي:* انتظار (WAIT) 🟡\n"
            f"• *السعر الحالي:* {gold_bars[-1]['c']}\n"
            f"• *سبب الانتظار:* {analysis.get('reason')}"
        )
        requests.post(tg_base + "/sendMessage", data={"chat_id": TELEGRAM_CHAT_ID, "text": wait_msg, "parse_mode": "Markdown"}, timeout=15)
        print("تم إرسال تقرير الانتظار إلى تيليجرام.")
        return

    labels = [b['t'] for b in gold_bars[-15:]]
    closes = [b['c'] for b in gold_bars[-15:]]
    entry_line = [analysis['entry'] for _ in range(15)]

    chart_config = {
        "type": "line",
        "data": {
            "labels": labels,
            "datasets": [
                {"label": "Gold Price", "data": closes, "borderColor": "gold", "fill": False},
                {"label": "AI Entry", "data": entry_line, "borderColor": "lime", "fill": False}
            ]
        },
        "options": {"title": {"display": True, "text": f"AI Institutional Analyst - {analysis['decision']}"}}
    }
    encoded = urllib.parse.quote(json.dumps(chart_config))
    chart_url = "https" + "://quickchart." + "io/chart?c=" + encoded

    direction = "شراء (BUY) 🟢" if analysis['decision'] == "BUY" else "بيع (SELL) 🔴"
    caption = (
        f"🤖 *تقرير المحلل الذكي للذهب (AI Analyst)* 🤖\n\n"
        f"• *القرار:* {direction}\n"
        f"• *نسبة ثقة الذكاء الاصطناعي:* {analysis.get('confidence')}\n"
        f"• *سعر الدخول:* {analysis.get('entry')}\n"
        f"• *وقف الخسارة (SL):* {analysis.get('sl')}\n"
        f"• *الهدف (TP):* {analysis.get('tp')}\n\n"
        f"🧠 *رؤية الذكاء الاصطناعي للسوق:*\n{analysis.get('reason')}"
    )
    requests.post(tg_base + "/sendPhoto", data={"chat_id": TELEGRAM_CHAT_ID, "photo": chart_url, "caption": caption, "parse_mode": "Markdown"}, timeout=15)
    print("تم إرسال توصية الذكاء الاصطناعي بنجاح.")

gold, dxy, tnx, news = get_market_snapshot()
if not gold or len(gold) < 15:
    print("السوق مغلق حالياً أو لم تتوفر شموع كافية للذهب. سيتم المحاولة في الدورة القادمة دون خطأ.")
else:
    analysis = ask_ai_analyst(gold, dxy, tnx, news)
    send_ai_report(analysis, gold)
