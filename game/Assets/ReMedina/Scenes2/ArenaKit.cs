// ReMedina — shared set-up for the S4/S5 arenas: finds Amal's citizen player, adds a joystick, places things on the ground
using ReLoopTN.Player;
using ReLoopTN.UI;
using UnityEngine;
using UnityEngine.UI;

namespace ReMedina.Scenes2
{
    public static class ArenaKit
    {
        /// Amal's CitizenPlayerController (kept from the copied MedinaStreet scene). Falls back to a tagged Player,
        /// then to a simple capsule so the scene never blocks.
        public static GameObject FindPlayer()
        {
            if (PlayerRig.I != null && PlayerRig.I.Player != null) return PlayerRig.I.Player.gameObject;
            var c = Object.FindAnyObjectByType<CitizenPlayerController>();
            if (c != null)
            {
                // Amal's camera in MedinaStreet follows her sandbox player: point it at the citizen.
                var cam = Camera.main;
                var tpc = cam != null ? cam.GetComponent<ThirdPersonCameraController>() : null;
                if (tpc != null) { tpc.SetTarget(c.transform); c.SetCameraTransform(cam.transform); }
                return c.gameObject;
            }
            var tagged = GameObject.FindGameObjectWithTag("Player");
            if (tagged != null) return tagged;
            var cap = GameObject.CreatePrimitive(PrimitiveType.Capsule);
            cap.name = "FallbackPlayer";
            cap.transform.position = Vector3.up;
            return cap;
        }

        /// Movement joystick: PlayerRig already makes one (plus a look pad); only add ours without the rig.
        public static void Joystick(Canvas canvas)
        {
            if (PlayerRig.I != null && PlayerRig.I.ControlsCanvas != null) { PlayerRig.I.SetControls(true); return; }
            var bg = S2Ui.Panel(canvas.transform, "Joystick", new Vector2(0, 0), new Vector2(300, 300), new Vector2(70, 60), new Color(1, 1, 1, 0.18f));
            var knob = S2Ui.Panel(bg.transform, "Knob", new Vector2(0.5f, 0.5f), new Vector2(130, 130), Vector2.zero, new Color(1, 1, 1, 0.55f));
            knob.raycastTarget = false;
            var j = bg.gameObject.AddComponent<VirtualJoystickUI>();
            j.Configure(bg.rectTransform, knob.rectTransform, false);
        }

        /// Ground point near (x,z) at roughly the arena height; returns false if it looks like a roof or a hole.
        public static bool Ground(Vector3 around, float refY, out Vector3 p)
        {
            p = around;
            var origin = new Vector3(around.x, refY + 6f, around.z);
            if (Physics.Raycast(origin, Vector3.down, out var hit, 20f, ~0, QueryTriggerInteraction.Ignore))
            {
                p = hit.point;
                return Mathf.Abs(hit.point.y - refY) < 0.8f;
            }
            p.y = refY;
            return true;
        }

        /// Open ground at about `dist` from center, preferring direction `dir`, rotating until no obstacle (fountain, wall).
        public static Vector3 OpenSpot(Vector3 center, Vector3 dir, float dist, float clearance = 1.2f)
        {
            for (int i = 0; i < 16; i++)
            {
                float ang = (i % 2 == 0 ? 1 : -1) * ((i + 1) / 2) * 25f;
                var d = Quaternion.Euler(0, ang, 0) * dir;
                for (float k = 1f; k >= 0.6f; k -= 0.2f)
                {
                    var c = center + d * dist * k;
                    if (!Ground(c, center.y, out var p)) continue;
                    if (Physics.CheckSphere(p + Vector3.up * (clearance + 0.2f), clearance, ~0, QueryTriggerInteraction.Ignore)) continue;
                    return p;
                }
            }
            return center + dir * dist * 0.5f;
        }

        public static Vector3 RandomGroundPoint(Vector3 center, float minR, float maxR)
        {
            for (int i = 0; i < 30; i++)
            {
                var r = Random.insideUnitCircle.normalized * Random.Range(minR, maxR);
                if (Ground(center + new Vector3(r.x, 0, r.y), center.y, out var p)) return p;
            }
            return center + new Vector3(minR, 0, 0);
        }

        public static void StripGameplay(GameObject go)
        {
            foreach (var c in go.GetComponentsInChildren<MonoBehaviour>(true))
            {
                if (c == null) continue;
                var ns = c.GetType().Namespace ?? "";
                if (ns.StartsWith("ReLoopTN") && !(c is ReLoopTN.Dev2.ProceduralCharacterMotion)) Object.Destroy(c);
            }
        }

        /// Amal's WorldHealthBar reads the name once in Awake; refresh it after PollueurEnemy.Configure.
        public static void SetBarLabel(GameObject enemy, string name)
        {
            var t = enemy.transform.Find("WorldHP_Canvas/Bg/Label");
            var txt = t != null ? t.GetComponent<Text>() : null;
            if (txt != null) txt.text = name;
        }

        /// Freeze/unfreeze the player (rig controls hidden too).
        public static void SetControls(GameObject player, bool on)
        {
            if (PlayerRig.I != null) { PlayerRig.I.SetControls(on); return; }
            var c = player != null ? player.GetComponent<CitizenPlayerController>() : null;
            c?.SetControlsEnabled(on);
        }

        public static Text Banner(Canvas c, string text)
        {
            var p = S2Ui.Panel(c.transform, "Banner", new Vector2(0.5f, 1), new Vector2(900, 120), new Vector2(0, -20), S2Ui.Dark);
            return S2Ui.Label(p.transform, text, 36, new Vector2(0.5f, 0.5f), new Vector2(880, 110), Vector2.zero);
        }
    }
}
