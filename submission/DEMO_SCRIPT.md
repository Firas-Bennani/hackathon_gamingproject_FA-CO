# ReMedina — 3-minute demo script

## Cast and devices

| Who | Device | Opens before the demo |
|---|---|---|
| **Speaker** | — | Talks, never clicks |
| **Phone** (citizen) | Android phone, `builds/ReMedina.apk`, server URL set in game settings | Game on S1, camera permission granted, 1 PET bottle + 1 can on the table |
| **Laptop** (collaborator + Rafiq) | Windows laptop running backend, n8n, `bot.py` | Tab 1 `http://localhost:8000/dashboard/index.html` (FR); Tab 2 `http://localhost:7860` (Rafiq voice, headset); terminal ready for curl |

Reset 5 minutes before (laptop terminal):
```
curl.exe -X POST http://localhost:8000/api/v1/admin/demo/reset
curl.exe -X POST http://localhost:8000/api/v1/admin/demo/step/morning
```

Accept one-liner (PowerShell, paste at 1:45 right after *Publier et payer*; rehearse it once):
```powershell
$b="http://localhost:8000/api/v1"; $m=((irm "$b/workers/w-am-salah/missions/available").missions | ? status -eq offered | select -Last 1).mission_id; irm -Method Post "$b/missions/$m/accept"; $m
```
If it prints nothing, skip the live end of mission and run `curl.exe -X POST http://localhost:8000/api/v1/admin/demo/step/collab_end_of_mission` (accepts, ends with the sample photo, declares the cash and queues Rafiq's call), then show **Paiements**.

## Timeline

| Time | Speaker says | Who clicks what |
|---|---|---|
| 0:00–0:15 | "In Tunis, barbechas recover our waste in 40 °C heat, with no protection and no fair price. ReMedina connects them to citizens and recyclers." | Phone: S1, tap **Citizen** (female avatar) |
| 0:15–0:30 | "The medina is dying… but you don't have to be a superhero." | Phone: S2 intro plays (black smoke, grey sky, the ad). Skip after the ad line |
| 0:30–0:55 | "Yasmine scans a real bottle. Our YOLO model runs on the phone and the Pollueur appears. She sorts it, takes a photo with GPS: her bag is now a real mission for a worker." | Phone: S3 mission checklist → **T1** scan the PET bottle → Plastikor → **T2** photo + GPS → T4 drop in the right bin. Points and street % go up |
| 0:55–1:30 | "Am Salah has no smartphone. Rafiq calls him in Darija, offers the mission, and explains the price. The numbers come from our backend, never from the AI." | Laptop Tab 2: connect → Rafiq greets, offers the Bab Souika mission. Laptop operator says "قداش؟" (how much?) then "إيه، نقبل" (yes I accept). Rafiq says the protection reminder |
| 1:30–1:45 | "If the heat becomes dangerous, missions are paused, with no penalty. If he feels unwell, Rafiq alerts his contact and, if it is severe, tells him to call 190." | Nobody clicks (narration only: do **not** run `heat_extreme` live, it pauses the missions used next) |
| 1:45–2:25 | "A plastic recycler orders 500 kg of PET in one sentence. They prepay; 80 % is held as the worker's guarantee. At delivery, YOLO counts the bottles in the photo, and the recycler pays the worker in cash." | Laptop Tab 1: **Créer une mission** → *Exemple* → *ReMedina AI lit* → *Publier et payer* → pay (demo). Terminal: run the **accept one-liner** below (Am Salah accepts his new mission; in real life he says yes to Rafiq). Tab 1: **Déclarer fin de mission** → Am Salah's mission → *Photo démo* (boxes appear) → *Vérifier* → **J'ai payé le travailleur en espèces** |
| 2:25–2:40 | "Rafiq calls the worker to check: did you get the cash? Yes releases the guarantee. No, and the guarantee pays him." | Tab 2: Rafiq's payment-check call; operator answers "إيه" (or keypad **1**). Tab 1: **Paiements** → hold released |
| 2:40–2:52 | "Every real kilo feeds the weekly boss of the neighbourhood. When they win, the medina comes back to life." | Phone: S5 boss (or laptop: `.../demo/step/boss_win`) → S6 victory (blue sky, birds) → S7 reward "5 GB mobile data" |
| 2:52–3:00 | "Fair pay, 80/5/3/12, heat protection, SDGs 8.8, 1.3, 5 and 13.1. Pilot: Bab Souika. ReMedina: you sort, they are protected, the medina revives." | Phone: tap **New week** |

Spare line if Rafiq is slow (deliberate path, up to 12 s): "Rafiq is thinking: before he speaks, every number is fact-checked against the backend."

## Fallbacks

| Problem | Do this |
|---|---|
| **Wi-Fi fails** | Laptop opens a hotspot (or use a phone hotspot); phone joins it; set the server URL in game settings to the laptop's new IP (`ipconfig`). Dashboard and backend are on `localhost`, unaffected |
| No internet at all (Claude, Groq, edge-tts unreachable) | Rafiq: play the recorded demo video (`submission/video`), or run `text_cli.py` only if the API is back. Platform demo still works (no external call). Game scan still works (on-device YOLO) |
| Phone game cannot reach the backend | Show the Windows build on the laptop (`http://localhost:8000`), or narrate the phone part and run `.../demo/step/scan_live` then `.../demo/step/collect` from the terminal |
| Voice (mic / WebRTC) fails | `.venv\Scripts\python rafiq\text_cli.py` (same brain, typed Darija); payment check: `text_cli.py --call-reason payment_check --mission <id>`, type `ey` |
| Rafiq payment call does not start | On the platform use the demo buttons **1** (yes) / **2** (no) |
| Camera does not detect | Use *Photo démo* on the platform; in game use the test image option of the scanner |
| Anything else | `.venv\Scripts\python scripts\run_demo.py` shows all 26 steps passing, then show the screenshots in `submission/screenshots/` |
