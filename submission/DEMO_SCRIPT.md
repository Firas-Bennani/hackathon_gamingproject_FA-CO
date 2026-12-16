> **Everything is submitted on GitHub:** https://github.com/Firas-Bennani/hackathon_gamingproject_FA-CO/tree/integration
> (branch `integration`: Unity game, backend, Rafiq, n8n, collaborator platform, docs and this submission folder).

# ReMedina — 3-minute demo script

## Cast and devices

| Who | Device | Ready before the demo |
|---|---|---|
| **Speaker** | — | Talks, never clicks |
| **Phone** (citizen) | Android phone with `builds/ReMedina.apk` (if the APK is not built: the Windows build on a second laptop or screen, with a webcam) | Game open on **S1**; ⚙ settings → server URL `http://<laptop-ip>:8000` → *Test connection* OK; camera permission granted; 1 PET bottle on the table |
| **Laptop** (backend, collaborator, Rafiq, boss) | Windows laptop running the backend (`scripts\start_backend.ps1`), n8n, `bot.py` | Tab 1 `http://localhost:8000/dashboard/` (FR); Tab 2 `http://localhost:7860` (Rafiq voice, headset); **Windows build** of the game played up to the **S5 shop** (server `http://localhost:8000`); a PowerShell terminal |

S4 (the 90 s villain round) is not played live: it is in the video and in `submission/screenshots/game/S4_Villain.png`.

Reset 5 minutes before (laptop terminal). The reset puts the neighbourhood boss back to 820/1000 kg. **Do not press "New week" while rehearsing**, because it sets the boss to 0 kg:
```
curl.exe -X POST http://localhost:8000/api/v1/admin/demo/reset
curl.exe -X POST http://localhost:8000/api/v1/admin/demo/step/morning
```
Then ⚙ → *Reset progress* on both game devices, and go back to S1 on the phone and to the S5 shop on the Windows build.

Accept one-liner (PowerShell, paste at 1:35 right after *Publier et payer*; rehearse it once):
```powershell
$b="http://localhost:8000/api/v1"; $m=((irm "$b/workers/w-am-salah/missions/available").missions | ? status -eq offered | select -Last 1).mission_id; irm -Method Post "$b/missions/$m/accept"; $m
```
If it prints nothing, skip the live end of mission and run `curl.exe -X POST http://localhost:8000/api/v1/admin/demo/step/collab_end_of_mission` (accepts, ends with the sample photo, declares the cash and queues Rafiq's call), then show **Paiements**.

## Timeline

| Time | Speaker says | Who clicks what |
|---|---|---|
| 0:00–0:10 | "In Tunis, barbechas recover our waste in 40 °C heat, with no protection and no fair price. ReMedina connects them to citizens and recyclers." | Phone, **S1**: three cards (Citizen / Worker / Collaborator). Tap **Citizen** |
| 0:10–0:25 | "The medina is dying… but you don't have to be a superhero." | Phone, **S2**: smoke, dead fish, grey sky, then the phone ad. Tap **Skip >>** right after the ad line |
| 0:25–0:55 | "Yasmine scans a real bottle. YOLO and a CLIP second opinion recognise it, and the Pollueur appears. If the AI is not sure, she chooses between 2 answers. Her selfie with the bag and her GPS turn it into a real mission for a worker. She walks to the micro-point and drops it in the right bin." | Phone, **S3**: **T1** camera on the PET bottle → Plastikor. **T2** selfie + GPS → "bag created". **T3** follow the arrow to the MicroPoint (~46 m). **T4** tap the right bin. Player and neighbourhood levels go up |
| 0:55–1:25 | "Am Salah has no smartphone. Rafiq calls him in Darija, offers the mission and explains the price. The numbers come from our backend, never from the AI." | Laptop Tab 2: connect → Rafiq greets and offers the Bab Souika mission. Operator says "قداش؟" (how much?), then "إيه، نقبل" (yes, I accept). Rafiq gives the protection reminder |
| 1:25–1:35 | "In dangerous heat, missions are paused with no penalty. If he feels unwell, Rafiq alerts his contact, and if it is severe, he tells him to call 190." | Nobody clicks (narration only: **don't** run `heat_extreme` live, it pauses the missions used next) |
| 1:35–2:15 | "A plastic recycler orders 500 kg of PET in one sentence and prepays; 80 % is held as the worker's guarantee. At delivery, YOLO counts the bottles in the photo, and the recycler pays the worker in cash." | Tab 1: **Créer une mission** → *Exemple* → *ReMedina AI lit* → *Publier et payer* → pay (demo). Terminal: **accept one-liner**. Tab 1: **Déclarer fin de mission** → Am Salah's mission → *Photo démo* (the boxes appear) → *Vérifier* → **J'ai payé le travailleur en espèces** |
| 2:15–2:30 | "Rafiq calls the worker to check: did you get the cash? Yes releases the guarantee. If he says no, the guarantee pays him." | Tab 2: payment-check call; the operator answers "إيه" (or keypad **1**). Tab 1: **Paiements** → hold released |
| 2:30–2:52 | "At the end of the week, the neighbourhood fights the boss. Every real kilo collected this week has already weakened it: 820 kg, so it has 41 % less health. When they win, the medina comes back to life, and the rewards are real." | Laptop Windows build, **S5**: buy the **sword** → fight (hit in the green-ring opening) → **S6** victory (blue sky, birds, a few seconds) → **S7**: live rewards → redeem **5 GB** |
| 2:52–3:00 | "Fair pay split 80/5/3/12, heat protection, SDGs 8.8, 1.3, 5 and 13.1. Pilot: Bab Souika. ReMedina: you sort, they are protected, the medina revives." | S7: **New week** (only now) |

Spare line if Rafiq is slow (deliberate path, up to 12 s): "Rafiq is thinking: before he speaks, every number is checked against the backend."
If the boss fight runs long in rehearsal, play the recorded 15 s clip of S5 → S6 instead, and show S7 live.

## Fallbacks

| Problem | Do this |
|---|---|
| **APK not built / phone not available** | Do S1–S3 on the Windows build on the laptop (server `http://localhost:8000`, webcam; without a camera the game uses a sample photo) |
| **Wi-Fi fails** | Laptop or phone hotspot; the phone joins it. ⚙ → server URL = the laptop's new IP (`ipconfig` or `GET /api/v1/server-info`) → *Test connection*. Dashboard, backend and the Windows build use `localhost` and are not affected |
| Phone cannot reach the backend | The game keeps going offline (points saved locally, toast "Offline — saved locally"), but the T1 scan needs the server: switch to the Windows build. Check the firewall rule for port 8000 and that the Wi-Fi profile is *Private* |
| No internet at all (Claude, Groq, edge-tts unreachable) | Game, vision (YOLO + CLIP run locally) and platform still work. Rafiq: play the recorded clip from the video |
| Voice (mic / WebRTC) fails | `.venv\Scripts\python rafiq\text_cli.py` (same brain, typed Darija); payment check: `text_cli.py --call-reason payment_check --mission <id>`, type `ey` |
| Rafiq payment call does not start | On the platform, use the demo buttons **1** (yes) / **2** (no) |
| Scan says "unsure" or "none" | Unsure: tap the right one of the 2 buttons (that is the feature). None: retake closer, on a plain background |
| Anything else | `.venv\Scripts\python scripts\run_demo.py` (26/26 steps), then the screenshots in `submission/screenshots/` |
