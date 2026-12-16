// ReMedina — drop-in player rig: spawns the chosen avatar (citizen/worker, male/female from RM.S), Amal's
// CitizenPlayerController + ThirdPersonCameraController (smooth follow), a touch joystick (bottom-left) and a look pad.
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.UI;
using ReLoopTN.Player;
using ReLoopTN.UI;

namespace ReMedina
{
    public class PlayerRig : MonoBehaviour
    {
        public GameObject citizenMale, citizenFemale, workerMale, workerFemale;
        [Tooltip("Empty = from RM.S (Role + AvatarGender). Else: citizen_male | citizen_female | worker_male | worker_female")]
        public string forceAvatar = "";
        public bool createJoystick = true;
        public bool createLookPad = true;
        public float cameraDistance = 4.2f;

        public static PlayerRig I { get; private set; }
        /// <summary>The spawned avatar (has CharacterController + CitizenPlayerController + HumanMotion).</summary>
        public Transform Player { get; private set; }
        public CitizenPlayerController Controller { get; private set; }
        public ThirdPersonCameraController CameraController { get; private set; }
        public Canvas ControlsCanvas { get; private set; }

        private void Awake()
        {
            I = this;
            RM.Ensure();
            Spawn();
        }

        public void Spawn()
        {
            if (Player != null) Destroy(Player.gameObject);
            string key = forceAvatar;
            if (string.IsNullOrEmpty(key))
                key = (RM.S.Role == "worker" ? "worker_" : "citizen_") + (RM.S.AvatarGender == "female" ? "female" : "male");
            GameObject prefab = key == "citizen_female" ? citizenFemale : key == "worker_male" ? workerMale : key == "worker_female" ? workerFemale : citizenMale;
            if (prefab == null) prefab = citizenMale;
            if (prefab == null) { Debug.LogError("[ReMedina] PlayerRig: no avatar prefab"); return; }

            var go = Instantiate(prefab, transform.position, transform.rotation);
            go.name = "Player";
            go.tag = "Player";
            Player = go.transform;
            if (go.GetComponent<CharacterController>() == null)
            {
                var cc = go.AddComponent<CharacterController>();
                cc.height = 1.8f; cc.radius = 0.3f; cc.center = new Vector3(0, 0.9f, 0);
            }
            Controller = go.GetComponent<CitizenPlayerController>();
            if (Controller == null) Controller = go.AddComponent<CitizenPlayerController>();
            if (go.GetComponent<HumanMotion>() == null) go.AddComponent<HumanMotion>();

            var cam = Camera.main;
            if (cam == null)
            {
                var cgo = new GameObject("Main Camera", typeof(Camera), typeof(AudioListener));
                cgo.tag = "MainCamera";
                cam = cgo.GetComponent<Camera>();
            }
            CameraController = cam.GetComponent<ThirdPersonCameraController>();
            if (CameraController == null) CameraController = cam.gameObject.AddComponent<ThirdPersonCameraController>();
            CameraController.SetTarget(Player);
            Controller.SetCameraTransform(cam.transform);

            if ((createJoystick || createLookPad) && ControlsCanvas == null) BuildControls();
        }

        /// <summary>Freeze/unfreeze movement (dialogs, cutscenes).</summary>
        public void SetControls(bool on)
        {
            if (Controller != null) Controller.SetControlsEnabled(on);
            if (ControlsCanvas != null) ControlsCanvas.gameObject.SetActive(on);
        }

        private void BuildControls()
        {
            ControlsCanvas = UiKit.Canvas("PlayerControls", 10, transform);
            if (createLookPad)
            {
                // right 55 % of the screen below the top bar: drag to orbit the camera
                var look = UiKit.Panel(ControlsCanvas.transform, new Color(0, 0, 0, 0), "LookPad");
                look.rectTransform.anchorMin = new Vector2(0.45f, 0); look.rectTransform.anchorMax = new Vector2(1, 0.8f);
                look.rectTransform.offsetMin = look.rectTransform.offsetMax = Vector2.zero;
                look.gameObject.AddComponent<VirtualJoystickUI>().Configure(null, null, true);
            }
            if (createJoystick)
            {
                var bg = UiKit.Panel(ControlsCanvas.transform, new Color(1, 1, 1, 0.18f), "Joystick");
                UiKit.Place(bg.rectTransform, new Vector2(0, 0), new Vector2(70, 70), new Vector2(300, 300));
                bg.sprite = Circle();
                var knob = UiKit.Panel(bg.transform, new Color(0.1f, 0.6f, 0.5f, 0.9f), "Knob");
                UiKit.Place(knob.rectTransform, new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(130, 130));
                knob.rectTransform.pivot = new Vector2(0.5f, 0.5f);
                knob.sprite = Circle(); knob.raycastTarget = false;
                var j = bg.gameObject.AddComponent<RigJoystick>();
                j.Init(bg.rectTransform, knob.rectTransform, 120f);
            }
        }

        private static Sprite _circle;
        private static Sprite Circle()
        {
            if (_circle != null) return _circle;
            const int n = 128;
            var t = new Texture2D(n, n, TextureFormat.RGBA32, false);
            for (int y = 0; y < n; y++)
                for (int x = 0; x < n; x++)
                {
                    float d = Vector2.Distance(new Vector2(x, y), new Vector2(n / 2f, n / 2f)) / (n / 2f);
                    t.SetPixel(x, y, new Color(1, 1, 1, Mathf.Clamp01((1f - d) * 20f)));
                }
            t.Apply();
            return _circle = Sprite.Create(t, new Rect(0, 0, n, n), new Vector2(0.5f, 0.5f));
        }
    }

    /// <summary>Touch/mouse joystick feeding CitizenPlayerController.SetMobileMoveInput (keyboard WASD keeps working).</summary>
    public class RigJoystick : MonoBehaviour, IPointerDownHandler, IDragHandler, IPointerUpHandler
    {
        private RectTransform _bg, _knob;
        private float _radius;
        public Vector2 Direction { get; private set; }

        public void Init(RectTransform bg, RectTransform knob, float radius) { _bg = bg; _knob = knob; _radius = radius; }

        public void OnPointerDown(PointerEventData e) => OnDrag(e);

        public void OnDrag(PointerEventData e)
        {
            if (!RectTransformUtility.ScreenPointToLocalPointInRectangle(_bg, e.position, e.pressEventCamera, out var p)) return;
            p -= _bg.rect.center;
            var c = Vector2.ClampMagnitude(p, _radius);
            _knob.anchoredPosition = c;
            Direction = c / _radius;
            Push();
        }

        public void OnPointerUp(PointerEventData e) { Direction = Vector2.zero; _knob.anchoredPosition = Vector2.zero; Push(); }

        private void Push()
        {
            var rig = PlayerRig.I;
            if (rig != null && rig.Controller != null) rig.Controller.SetMobileMoveInput(Direction);
        }
    }
}
