// ReMedina — JsonUtility DTOs shared by the game and the backend client.
using System;

namespace ReMedina
{
    [Serializable] public class ClassifyGuess { public string material; public float confidence; public string source; }

    [Serializable] public class ClassifyResult
    {
        public string material;      // pet | can | cardboard | glass | organic | null (empty string after JsonUtility)
        public float confidence;
        public string status;        // sure | unsure | none
        public ClassifyGuess[] guesses;
        public string count_mode;    // items | weight_only
        public string image_phash;
        public float elapsed_ms;
        public bool offline;         // true = local guess (server unreachable)
        public bool IsSure => status == "sure" && !string.IsNullOrEmpty(material);
    }

    [Serializable] public class PointsResult
    {
        public int player_points, player_level, neighbourhood_points, neighbourhood_level;
        public int delta;            // points earned by this call (ReportTask)
        public string message;
        public bool offline;         // true = computed locally (server unreachable)
    }

    // GET /api/v1/citizens/{id}/progress
    [Serializable] public class BossDto { public float target_kg, current_kg, progress_pct; public bool defeated; }
    [Serializable] public class IndividualDto
    {
        public string citizen_id, display_name;
        public int points, points_pending, points_week, level, streak_days;
    }
    [Serializable] public class CollectiveDto
    {
        public string neighbourhood_id, name;
        public int week_no, collective_points, collective_points_pending, collective_level, next_level_at, citizens;
        public float street_progress_pct;
        public BossDto boss;
    }
    [Serializable] public class ProgressDto { public IndividualDto individual; public CollectiveDto collective; }

    [Serializable] public class CitizenDto
    {
        public string citizen_id, display_name, neighbourhood_id;
        public int points, points_pending, level, streak_days;
    }

    [Serializable] public class ScanDto { public string scan_id, status, material; }

    [Serializable] public class BagDto
    {
        public string bag_id, qr_token, qr_exp, status;
        public int expected_points;
    }

    [Serializable] public class WsEvent
    {
        public string type;          // pollueur_spawned | bag_collected | street_progress | boss_progress | boss_defeated | worker_hero
    }

    [Serializable] public class CitizenCreate
    {
        public string display_name, age_band = "adult", neighbourhood_id = "bab-souika";
    }

    [Serializable] public class TaskReport { public string citizen_id, mission_id, task_id, neighbourhood_id; }
    [Serializable] public class RedeemReq { public string reward_id; }
    [Serializable] public class ScanCreate { public string citizen_id, material, image_phash; public float confidence; }
    [Serializable] public class BagCreate
    {
        public string citizen_id;
        public string[] scan_ids;
        public string handover_type = "micropoint";
        public double lat, lon;
        public bool medina_flag = true;
        public float weight_kg;
        public string material;
    }
}
