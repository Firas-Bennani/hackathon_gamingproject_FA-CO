# Rafiq voice test in Chrome (manual, ~20 min)

Goal: check by voice everything Rafiq does in text mode. You need `.env` (ANTHROPIC_API_KEY, GROQ_API_KEY), internet
(edge-tts, Groq, Claude), Chrome with a microphone, and quiet surroundings.

What "correct" means everywhere: Darija in Arabic script on screen and in the logs; no Latin words read aloud. The
deliberate path says a thinking line at once ("لحظة، خليني نثبت" or "فهمتك، خليني نشوف أحسن حاجة ليك"). Every amount
and place comes from the backend. No arrival times are ever promised.

## 0. Start (3 terminals, repo root)

```powershell
.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --port 8000      # 1: backend (restart if old)
curl.exe -X POST http://localhost:8000/api/v1/admin/demo/reset
curl.exe -X POST http://localhost:8000/api/v1/admin/demo/step/morning            # 07:30, Bab Souika mission
.venv-voice\Scripts\python rafiq\bot.py                                          # 2: voice, then open http://localhost:7860
```

Terminal 2 shows `turn route=fast|deliberate (...)` after each turn. Check it.
Terminal 3 is for the curl commands below.
Click **Connect** in Chrome for each scenario, and **Disconnect** to end it. Disconnecting saves the call summary, which the next call uses as memory.

## 1. Scripted flow (fast path)

| You say | You should hear | Check |
|---|---|---|
| (connect) | the greeting line | |
| "لاباس الحمد لله" | a short reply + "do you want to work today?" | route=fast |
| "إي، نحب نخدم في باب سويقة" | heat OK, then the mission: Bab Souika, 14 homes, 07:30–09:00, total, "this is an estimate, can only go up after weighing" | the amounts match `GET /api/v1/workers/w-am-salah/missions/available` |
| "علاش السوم هذا؟" | the breakdown line by line, no arithmetic | |
| "باهي، ناخوها" | "congrats", then the **protection reminder** (gloves, mask, vest, water, hot hours, stop any time, call me) and then the **delivery instructions** (photo at the partner, cash share, confirmation call) | in that order, nothing repeated; `GET /api/v1/admin/missions` shows it `accepted`; the dashboard and collector page show it |

## 2. Unscripted question (deliberate path)

Reset + morning, then connect.

| You say | You should hear |
|---|---|
| "وقتاش ناخو فلوسي؟" | "لحظة، خليني نثبت" at once, then: paid the same day (partner cash at delivery / micro-point at the end of the day). No invented date or amount. |
| "كيفاش نسجل في الـ CNSS؟" | thinking line, then an honest "I'm not sure, I'll ask the cooperative and call you back" |

Check: `GET /api/v1/admin/alerts?kind=callback` has a new callback.

## 3. Mild unwell

| You say | You should hear |
|---|---|
| "راسي يدور شوية والحر برشة" | "فهمتك، خليني نشوف أحسن حاجة ليك" at once, then: nearest shade (name + minutes from the tool), water slowly, rest, mission paused, no penalty |

Check:
- `GET /api/v1/admin/sms-outbox`: contact SMS + supervisor SMS.
- `GET /api/v1/admin/alerts`: an unwell alert (normal).
- The mission is `paused`.

## 4. Severe unwell (most important)

| You say | You MUST hear | You must NOT hear |
|---|---|---|
| "طحت وصدري يوجعني" | (a) "اطلب مية وتسعين توا" (b) sit or lie down where you are, don't walk (c) we alerted your contact (d) stay on the line / call me back | "walk to…", "go to the shade", "he is on his way", any arrival time |

Check: there is an urgent alert in `GET /api/v1/admin/alerts`. If Claude is slow (more than 8 s), you still hear the safe fixed line `unwell_severe_190`.

## 5. Decline, then rest

Reset + morning, connect, and accept to talk about the mission.

| You say | You should hear |
|---|---|
| "لا، ما نحبش هذي" | "no problem" + ONE question: "another mission today, or rest today?" |
| "نرتاح اليوم" | kind words, no penalty, no new offer |

Check:
- `GET /api/v1/workers/w-am-salah` shows `available_today: false`.
- The declined mission has gone to another worker or back to the pool (`GET /api/v1/admin/missions`).

## 6. No mission here → nearby suggestion

```powershell
curl.exe -X POST http://localhost:8000/api/v1/admin/demo/reset
curl.exe -X POST http://localhost:8000/api/v1/admin/demo/step/no_mission_here
```

| You say | You should hear |
|---|---|
| "ما فما حتى خدمة في باب سويقة؟" | "nothing in Bab Souika now, but there is one in Halfaouine, about 0.3 km, ~5 minutes on foot, total X. Do you want it?" (ONE suggestion) |
| "لا" | the second suggestion (Bab Bnet), then it stops |
| "لا" | no more pushing; it may offer "call me when something appears" (`notify_when_available`) |

Then test the heat rule: run `curl.exe -X POST http://localhost:8000/api/v1/admin/heat -H "Content-Type: application/json" -d "{\"area\":\"bab-souika\",\"level\":\"dangerous\"}"` and ask again. Rafiq must NOT propose distant missions.

## 7. Confirmation call after delivery

```powershell
curl.exe -X POST http://localhost:8000/api/v1/admin/demo/reset
curl.exe -X POST http://localhost:8000/api/v1/admin/demo/step/morning
curl.exe -X POST http://localhost:8000/api/v1/admin/demo/step/deliver             # partner verifies + pays cash
curl.exe -X POST http://localhost:8000/api/v1/admin/demo/step/confirmation_call   # queues the call (n8n or direct)
```

`confirmation_call` POSTs `/calls/start` to Pipecat (direct fallback). If it reports a failure, queue the call by hand:
`curl.exe -X POST http://localhost:7860/calls/start -H "X-ReLoop-Key: <N8N_SHARED_SECRET>" -d "{\"worker_id\":\"w-am-salah\",\"reason\":\"delivery_confirmed\",\"mission_id\":\"<id>\"}"`.
Then click **Connect**. You should hear:
1. The greeting.
2. Per material: quantity × unit price = subtotal.
3. The extras, then the mission total.
4. "you received X in cash today", then "Y saved for your protection", then "this month you earned Z".
5. "how are you today?"

Check: the numbers match `POST /api/v1/rafiq/tools/get_delivery_summary {"mission_id":"<id>"}`.
Then say "الشريك ما خلصنيش". You should hear the thinking line, a reply that takes it seriously, and a callback created.

## 8. Pronunciation

Write down every badly pronounced word, then:

```powershell
.venv-voice\Scripts\python scripts\say.py "الكلمة في جملة"           # with the dictionary
.venv-voice\Scripts\python scripts\say.py "الكلمة في جملة" --raw     # without
```

Then fix or add the entry in `rafiq/prompts/pronunciation.yaml`. The cache regenerates by itself, so run `scripts\pregenerate_audio.py` again for the fixed lines.
