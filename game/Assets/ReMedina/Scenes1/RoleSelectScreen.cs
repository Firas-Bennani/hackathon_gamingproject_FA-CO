// ReMedina — S1_RoleSelect: "Choose your role" (Citizen / Worker / Collaborator) + equal-prominence worker avatar choice.
using UnityEngine;
using UnityEngine.UI;

namespace ReMedina.Scenes1
{
    public class RoleSelectScreen : MonoBehaviour
    {
        [SerializeField] private GameObject maleWorkerPrefab;
        [SerializeField] private GameObject femaleWorkerPrefab;

        private GameObject _rolePanel, _avatarPanel;
        private RenderTexture _rtMale, _rtFemale;

        private void Start()
        {
            RM.Ensure();
            var canvas = UiKit.Canvas("S1_UI", 10);
            var bgTex = Resources.Load<Texture2D>("UI/ReLoopStartBg");
            S1Kit.Background(canvas.transform, bgTex);
            var shade = UiKit.Panel(canvas.transform, new Color(0.02f, 0.05f, 0.08f, 0.45f), "Shade");
            shade.raycastTarget = false;

            BuildRolePanel(canvas.transform);
            BuildAvatarPanel(canvas.transform);
            _avatarPanel.SetActive(false);
        }

        private void BuildRolePanel(Transform root)
        {
            _rolePanel = new GameObject("RolePanel", typeof(RectTransform));
            _rolePanel.transform.SetParent(root, false);
            UiKit.Stretch((RectTransform)_rolePanel.transform);
            var t = _rolePanel.transform;

            // The background artwork already carries the ReMedina logo (top centre).
            var band = S1Kit.Box(t, new Color(0, 0, 0, 0.45f), new Vector2(0.5f, 0.42f), new Vector2(0, 250), new Vector2(1720, 100), "TitleBand");
            band.raycastTarget = false;
            S1Kit.Title(t, "Choose your role", 68, new Vector2(0.5f, 0.42f), new Vector2(0, 250), new Vector2(1400, 100));

            Vector2 size = new Vector2(520, 380);
            S1Kit.CardButton(t, "Citizen", "Sort your waste, beat the Pollueurs,\nlevel up your neighbourhood", S1Kit.Teal,
                new Vector2(0.5f, 0.42f), new Vector2(-580, 0), size, () => Pick("citizen"));
            S1Kit.CardButton(t, "Worker", "Collect waste in the medina,\nsort it right, earn bonuses", S1Kit.Saffron,
                new Vector2(0.5f, 0.42f), new Vector2(0, 0), size, () => Pick("worker"));
            S1Kit.CardButton(t, "Collaborator", "Partners & municipality:\nopen the dashboard", S1Kit.Blue,
                new Vector2(0.5f, 0.42f), new Vector2(580, 0), size, () => Pick("collaborator"));

            var foot = UiKit.Label(t, "Tunis medina · fair pay for informal workers · cleaner streets", 30, TextAnchor.MiddleCenter, new Color(1, 1, 1, 0.85f));
            UiKit.Place(foot.rectTransform, new Vector2(0.5f, 0f), new Vector2(0, 40), new Vector2(1600, 60));
            UiKit.Button(t, "Open Medina 3D >", () => SceneFlow.Go("MedinaStreet"), new Vector2(1f, 0f), new Vector2(-28, 28), new Vector2(310, 74), S1Kit.Teal);
        }

        private void BuildAvatarPanel(Transform root)
        {
            _avatarPanel = new GameObject("AvatarPanel", typeof(RectTransform));
            _avatarPanel.transform.SetParent(root, false);
            UiKit.Stretch((RectTransform)_avatarPanel.transform);
            var t = _avatarPanel.transform;
            UiKit.Panel(t, new Color(0.02f, 0.04f, 0.06f, 0.55f), "AvatarShade").raycastTarget = false;

            S1Kit.Title(t, "Choose your worker", 84, new Vector2(0.5f, 1f), new Vector2(0, -40), new Vector2(1400, 120));
            var sub = UiKit.Label(t, "Same job, same pay, same respect.", 40, TextAnchor.MiddleCenter, new Color(1f, 0.93f, 0.75f));
            UiKit.Place(sub.rectTransform, new Vector2(0.5f, 1f), new Vector2(0, -160), new Vector2(1400, 60));

            _rtMale = AvatarPreview.Create(maleWorkerPrefab, new Vector3(1000, 0, 0));
            _rtFemale = AvatarPreview.Create(femaleWorkerPrefab, new Vector3(1100, 0, 0));
            AvatarCard(t, "Male worker", _rtMale, new Vector2(-330, 0), "male");
            AvatarCard(t, "Female worker", _rtFemale, new Vector2(330, 0), "female");

            UiKit.Button(t, "< Back", () => { _avatarPanel.SetActive(false); _rolePanel.SetActive(true); },
                new Vector2(0f, 1f), new Vector2(40, -40), new Vector2(260, 110), new Color(0, 0, 0, 0.6f));
        }

        private void AvatarCard(Transform parent, string label, RenderTexture rt, Vector2 offset, string gender)
        {
            var card = S1Kit.Box(parent, S1Kit.Card, new Vector2(0.5f, 0.45f), offset, new Vector2(580, 720), "Card_" + gender);
            var imgGo = new GameObject("Preview", typeof(RectTransform), typeof(RawImage));
            imgGo.transform.SetParent(card.transform, false);
            var img = imgGo.GetComponent<RawImage>();
            img.texture = rt; img.raycastTarget = false;
            UiKit.Place(img.rectTransform, new Vector2(0.5f, 1f), new Vector2(0, -20), new Vector2(540, 470));
            var name = UiKit.Label(card.transform, label, 48, TextAnchor.MiddleCenter, Color.white);
            name.fontStyle = FontStyle.Bold;
            UiKit.Place(name.rectTransform, new Vector2(0.5f, 0f), new Vector2(0, 160), new Vector2(540, 70));
            UiKit.Button(card.transform, "Play", () => PickWorker(gender), new Vector2(0.5f, 0f), new Vector2(0, 24), new Vector2(420, 120), S1Kit.Saffron);
        }

        private void Pick(string role)
        {
            RM.S.Role = role;
            RM.S.Save();
            if (role == "citizen") SceneFlow.Go(SceneFlow.S2);
            else if (role == "worker") { _rolePanel.SetActive(false); _avatarPanel.SetActive(true); }
            else
            {
                UiKit.Toast("Opening the collaborator dashboard…");
                SceneFlow.OpenDashboard();
            }
        }

        private void PickWorker(string gender)
        {
            RM.S.Role = "worker";
            RM.S.AvatarGender = gender;
            RM.S.Save();
            SceneFlow.Go(SceneFlow.Worker);
        }

        private void OnDestroy()
        {
            if (_rtMale != null) _rtMale.Release();
            if (_rtFemale != null) _rtFemale.Release();
        }
    }

    /// <summary>Renders a character prefab, slowly turning, into a RenderTexture (for UI cards).</summary>
    public class AvatarPreview : MonoBehaviour
    {
        public static RenderTexture Create(GameObject prefab, Vector3 at)
        {
            var rt = new RenderTexture(540, 470, 24) { name = "AvatarRT" };
            var root = new GameObject("AvatarPreview_" + (prefab != null ? prefab.name : "none"));
            root.transform.position = at;
            if (prefab != null)
            {
                var vis = S1Kit.InstantiateVisual(prefab, root.transform, Vector3.zero, Quaternion.identity,
                    typeof(ReLoopTN.Dev2.BarbechaWorkerAI), typeof(CharacterController), typeof(Rigidbody), typeof(Collider));
                vis.AddComponent<AvatarPreview>();
            }
            var camGo = new GameObject("AvatarCam");
            camGo.transform.SetParent(root.transform, false);
            camGo.transform.localPosition = new Vector3(0, 1.05f, 3.1f);
            camGo.transform.localRotation = Quaternion.Euler(6, 180, 0);
            var cam = camGo.AddComponent<Camera>();
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = new Color(0.93f, 0.85f, 0.70f);
            cam.fieldOfView = 38; cam.nearClipPlane = 0.1f; cam.farClipPlane = 20f;
            cam.targetTexture = rt;
            var lightGo = new GameObject("AvatarLight");
            lightGo.transform.SetParent(root.transform, false);
            lightGo.transform.localPosition = new Vector3(1.2f, 2.5f, 2.5f);
            var l = lightGo.AddComponent<Light>();
            l.type = LightType.Point; l.range = 8; l.intensity = 2.5f; l.color = new Color(1f, 0.95f, 0.85f);
            return rt;
        }

        private void Update()
        {
            transform.localRotation = Quaternion.Euler(0, Mathf.Sin(Time.time * 0.8f) * 35f, 0);
        }
    }
}
