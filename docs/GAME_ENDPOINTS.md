# ReMedina — endpoints the game uses (final list, Workstream A, 16 Dec)

**Server URL (game settings screen):** `http://<laptop-LAN-IP>:8000` — demo laptop: Wi-Fi `http://192.168.100.3:8000`
(Ethernet `192.168.1.29` when plugged). API base = `<server>/api/v1`. The backend prints its LAN URLs at startup and
returns them at `GET /api/v1/server-info`.

- **Auth: none.** No header is needed for any endpoint below (the `X-ReLoop-Key` header is only for n8n ↔ backend).
- JSON bodies: header `Content-Type: application/json`. `/vision/classify` is `multipart/form-data`.
- CORS: every origin allowed. Errors: HTTP 4xx `{"detail": {"error": "<code>", ...}}`; 422 = FastAPI validation error.
- Seed ids: neighbourhood `bab-souika`, citizen `cit-yasmine` (120 credited points), workers `w-am-salah`, `w-karim`.
- Mock mode (`MOCK_MODE=1`) answers every endpoint with the examples of `docs/API_CONTRACT.md` (header `X-ReMedina-Mock: 1`).
- Reset the demo world: `POST /api/v1/admin/demo/reset` (no body).

## Summary

| # | Method | Path (after `/api/v1`) | Scene |
|---|---|---|---|
| 1 | GET | `/server-info` | settings: check connection |
| 2 | POST | `/citizens` | first launch |
| 3 | GET | `/citizens/{citizen_id}` | HUD points |
| 4 | GET | `/citizens/{citizen_id}/progress` | HUD individual + collective (NEW) |
| 5 | POST | `/vision/classify` | camera → material (server fallback) |
| 6 | POST | `/scans` | Pollueur spawn |
| 7 | POST | `/scans/{scan_id}/sort` | 3 s sorting mini-game |
| 8 | POST | `/bags` | handover (pickup with lat/lon → becomes a worker mission) |
| 9 | GET | `/bags/{bag_id}` | waiting / assigned / collected |
| 10 | POST | `/qr/issue` | refresh the bag QR (60 s) |
| 11 | GET | `/neighbourhoods/{nb_id}` | street + boss + heroes |
| 12 | GET | `/neighbourhoods/{nb_id}/progress` | collective level, week, boss % (NEW) |
| 13 | GET | `/rewards?citizen_id=` | rewards shop (NEW) |
| 14 | POST | `/citizens/{citizen_id}/redeem` | exchange points (e.g. 5 GB data) (NEW) |
| 15 | POST | `/neighbourhoods/{nb_id}/new-week` | "new week" button (NEW) |
| WS | — | `ws://<ip>:8000/ws/neighbourhood/{nb_id}` | live events |

## Details

### 1. `GET /server-info`
```json
{"lan_ips": ["192.168.100.3", "192.168.1.29"], "port": 8000,
 "dashboard_url": "http://192.168.100.3:8000/dashboard/", "api_base": "http://192.168.100.3:8000/api/v1",
 "ws_url": "ws://192.168.100.3:8000/ws/neighbourhood/bab-souika", "collector_url": "http://192.168.100.3:8000/collector",
 "dashboard_urls": ["..."], "api_bases": ["..."]}
```
`lan_ips[0]` = the default-route address. A virtual adapter (e.g. `172.24.x.x` Hyper-V) may be listed: ignore it.

### 2. `POST /citizens`
Body `{"display_name": "Yasmine", "age_band": "minor", "neighbourhood_id": "bab-souika"}` (`age_band`: `minor` | `adult`).
```json
{"citizen_id": "cit_1cf6cc04b2", "display_name": "Yasmine", "age_band": "minor", "neighbourhood_id": "bab-souika",
 "points": 0, "level": 1, "streak_days": 0, "last_sort_date": null}
```
Errors: 404 `neighbourhood_not_found`.

### 3. `GET /citizens/{citizen_id}`
Same as above + `"points_pending": 45`. `points` = credited (spendable); `points_pending` = waiting for a worker.

### 4. `GET /citizens/{citizen_id}/progress` (NEW)
```json
{"individual": {"citizen_id": "cit-yasmine", "display_name": "Yasmine", "points": 120, "points_pending": 45,
                "points_week": 0, "level": 1, "streak_days": 3},
 "collective": {"neighbourhood_id": "bab-souika", "name": "Bab Souika", "week_no": 1, "week_started_at": null,
                "collective_points": 1095, "collective_points_pending": 6075, "collective_level": 3,
                "next_level_at": 1500, "citizens": 14, "street_progress_pct": 34.0,
                "boss": {"target_kg": 1000.0, "current_kg": 820.0, "defeated": false, "progress_pct": 82.0}}}
```
Collective level = 1 + weekly collective points // 500 (DEMO). Use it after each task (sort, bag, confirm) to show
"+X for you / +X for the neighbourhood". Points become credited when the worker confirms the bag.

### 5. `POST /vision/classify` (owned by the vision workstream; shape from the contract)
`multipart/form-data`, field **`image`** (jpg/png). Response `{"material": "pet", "confidence": 0.91, "image_phash": "8f0f1e3c3c1e0f8f"}`.
Then send `material`, `confidence`, `image_phash` to `/scans`. 503 `vision_model_missing` if the model is not installed.

### 6. `POST /scans`
Body `{"citizen_id": "...", "material": "pet|can|cardboard|glass|organic", "confidence": 0.93, "image_phash": "f0e1..."}`.
```json
{"scan_id": "scan_a40bd3ce40", "status": "ok", "material": "pet", "pollueur": {"type": "plastikor", "level": 1}}
```
`status`: `ok` | `duplicate` (same phash today) | `capped`; `pollueur` null unless ok.
Pollueurs: pet→plastikor, can→canetor, glass→verrax, cardboard→kartonix, organic→organox.

### 7. `POST /scans/{scan_id}/sort`
Body `{"chosen_bin": "pet", "time_ms": 1850}`.
```json
{"scan_id": "scan_a40bd3ce40", "correct": true, "points_pending": 10, "streak_bonus_pending": 0, "streak_days": 1,
 "tip_key": "tip_pet_ok"}
```
409 `scan_duplicate` / `scan_capped` / `already_sorted`.

### 8. `POST /bags`
Body `{"citizen_id": "...", "scan_ids": ["scan_..."], "handover_type": "pickup", "lat": 36.8049, "lon": 10.1687, "medina_flag": true}`
(`pickup` needs `lat`/`lon`, x1.5 points; `micropoint` x1.2, no lat/lon).
```json
{"bag_id": "bag_08af0af7b8", "qr_token": "eyJ0...", "qr_exp": 1797384020, "items": {"pet": 1},
 "expected_points": 15, "expected_points_with_quality": 18, "status": "waiting"}
```
The backend posts the event `bag_created` to n8n. A pickup bag becomes a **worker mission** at the next dispatch
(`POST /api/v1/dispatch/run {"neighbourhood_id": "bab-souika"}` — run by n8n / the demo `morning` step); then
`GET /bags/{id}` shows `status: "assigned"` and `mission_id`. Errors: 400 `pickup_needs_lat_lon`,
`unknown_or_foreign_scan`; 409 `scan_already_in_bag`, `no_valid_scans`.

### 9. `GET /bags/{bag_id}`
```json
{"bag_id": "...", "citizen_id": "...", "neighbourhood_id": "bab-souika", "items": {"pet": 1}, "correct_count": 1,
 "handover_type": "pickup", "status": "waiting", "quality_ok": null, "est_kg": 0.03, "mission_id": null,
 "medina_flag": true, "collected_by_display": null}
```

### 10. `POST /qr/issue`
Body `{"subject_type": "bag", "subject_id": "bag_..."}` → `{"subject_type": "bag", "subject_id": "...", "qr_token": "...", "exp": 1797384020, "ttl_seconds": 60}`.

### 11. `GET /neighbourhoods/{nb_id}`
```json
{"neighbourhood_id": "bab-souika", "name": "Bab Souika", "city": "Tunis", "progress_pct": 37.0,
 "boss": {"target_kg": 1000.0, "current_kg": 820.03, "defeated": false, "progress_pct": 82.0}, "heroes": ["Am Salah"]}
```
(`boss.progress_pct` is new, additive.)

### 12. `GET /neighbourhoods/{nb_id}/progress` (NEW)
The `collective` object of #4.

### 13. `GET /rewards?citizen_id=cit-yasmine` (NEW; `citizen_id` optional)
```json
{"rewards": [
  {"id": "data-1gb", "kind": "individual", "cost_points": 100, "title_fr": "1 Go de data mobile", "title_en": "1 GB mobile data",
   "title_ar": "1 جيغا أنترنت", "partner": "DEMO operator", "can_redeem": true, "reason": null},
  {"id": "data-5gb", "kind": "individual", "cost_points": 400, "...": "...", "can_redeem": false, "reason": "not_enough_points"},
  {"id": "metro-ticket", "kind": "individual", "cost_points": 150, "...": "..."},
  {"id": "collective-data-5gb", "kind": "collective", "cost_points": 0, "title_en": "5 GB for the neighbourhood (boss defeated)",
   "can_redeem": false, "reason": "boss_not_defeated"}],
 "citizen_points": 120, "demo": true}
```
`reason`: `not_enough_points` | `boss_not_defeated` | `already_claimed_this_week` | null.

### 14. `POST /citizens/{citizen_id}/redeem` (NEW)
Body `{"reward_id": "data-5gb"}`.
```json
{"citizen_id": "cit-yasmine", "reward": {"id": "data-1gb", "kind": "individual", "cost_points": 100, "...": "..."},
 "points_spent": 100, "citizen_points": 20, "level": 1, "voucher_code": "DEMO-4B09E7", "week_no": 1, "demo": true}
```
Errors: 404 `reward_not_found` / `citizen_not_found`; 409 `{"detail": {"error": "not_enough_points"|"boss_not_defeated"|"already_claimed_this_week", "needed": 400, "have": 120}}`.
Only credited points can be spent. The collective reward is free once per week per citizen after the boss is defeated.

### 15. `POST /neighbourhoods/{nb_id}/new-week` (NEW)
Body optional: `{"reset_street": false}` (true also resets the street progress to 0).
```json
{"type": "new_week", "neighbourhood_id": "bab-souika", "week_no": 2,
 "boss": {"target_kg": 1000.0, "current_kg": 0.0, "defeated": false, "progress_pct": 0.0}, "progress_pct": 34.0,
 "previous": {"boss_current_kg": 1000.0, "boss_defeated": true, "progress_pct": 34.0}}
```
Weekly collective points restart at 0. Also broadcast on the WebSocket (without `previous`).

### WebSocket `ws://<ip>:8000/ws/neighbourhood/bab-souika` (also `/api/v1/ws/...`)
First message `{"type": "hello", ...}`; send text `ping` → `{"type": "pong"}`. Events:
`pollueur_spawned {scan_id, pollueur, level}`, `bag_collected {bag_id, worker_display, points}`,
`street_progress {neighbourhood_id, progress_pct}`, `boss_progress {current_kg, target_kg}`,
`boss_defeated {reward: "collective_mobile_data"}`, `worker_hero {worker_display, message_key}`,
`heat_alert {level, area}`, `new_week {neighbourhood_id, week_no, boss, progress_pct}` (NEW).

### Worker side (for the demo, not the game)
Collector page: `http://<ip>:8000/collector` (scans the bag QR → `POST /qr/validate` → `POST /bags/{id}/confirm`,
which credits the citizen and sends `bag_collected`, `street_progress`, `boss_progress`, `worker_hero`).
Dashboard: `http://<ip>:8000/dashboard/`.
