# ReMedina — endpoints the game uses (v1, draft — refined below when marked NEW)

Base URL: `http://<laptop-LAN-IP>:8000/api/v1` (e.g. `http://192.168.100.3:8000/api/v1` on Wi-Fi).
Auth: **none** for game endpoints (no header). Send `Content-Type: application/json` for JSON bodies.
Errors: HTTP 4xx `{"detail": {"error": "<code>"}}`. CORS: all origins allowed.

| # | Method | Path | Body | Returns (key fields) |
|---|---|---|---|---|
| 1 | GET | `/server-info` (NEW) | – | `{lan_ips, port, dashboard_url, api_base}` |
| 2 | POST | `/citizens` | `{display_name, age_band: "minor"\|"adult", neighbourhood_id: "bab-souika"}` | `{citizen_id, points, level, streak_days, ...}` |
| 3 | GET | `/citizens/{citizen_id}` | – | `{citizen_id, points, points_pending, level, streak_days}` |
| 4 | POST | `/vision/classify` | multipart field `image` (jpg/png) | `{material, confidence, image_phash}` |
| 5 | POST | `/scans` | `{citizen_id, material: pet\|can\|cardboard\|glass\|organic, confidence, image_phash}` | `{scan_id, status: ok\|duplicate\|capped, pollueur: {type, level}\|null}` |
| 6 | POST | `/scans/{scan_id}/sort` | `{chosen_bin, time_ms}` | `{correct, points_pending, streak_days, tip_key}` |
| 7 | POST | `/bags` | `{citizen_id, scan_ids: [...], handover_type: "pickup"\|"micropoint", lat, lon, medina_flag}` | `{bag_id, qr_token, qr_exp, expected_points, status}` |
| 8 | GET | `/bags/{bag_id}` | – | `{status: waiting\|assigned\|collected, mission_id, collected_by_display}` |
| 9 | POST | `/qr/issue` | `{subject_type: "bag", subject_id}` | `{qr_token, exp}` (60 s) |
| 10 | GET | `/neighbourhoods/{nb_id}` | – | `{progress_pct, boss: {target_kg, current_kg, defeated}, heroes}` |
| 11 | GET | `/rewards` (NEW, planned) | – | catalogue |
| 12 | POST | `/citizens/{citizen_id}/redeem` (NEW, planned) | `{reward_id}` | new balance |
| 13 | POST | `/neighbourhoods/{nb_id}/new-week` (NEW, planned) | – | boss reset |

WebSocket: `ws://<ip>:8000/ws/neighbourhood/bab-souika` (events `pollueur_spawned`, `bag_collected`,
`street_progress`, `boss_progress`, `boss_defeated`, `worker_hero`).

Full examples: `docs/API_CONTRACT.md`. This file will be refined with exact JSON shapes.
