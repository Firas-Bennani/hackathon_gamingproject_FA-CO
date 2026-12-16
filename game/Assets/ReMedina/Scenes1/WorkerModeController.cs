// ReMedina — W_WorkerMode: Amal's medina with the chosen worker avatar (male/female). Collect waste with her pickup
// system, then sort it with her sorting mini-game (right bin = bonus); worker points + bonus shown on our HUD.
using System.Collections;
using System.Reflection;
using ReLoopTN.Dev2;
using ReLoopTN.Shared;
using UnityEngine;
using UnityEngine.UI;

namespace ReMedina.Scenes1
{
    public class WorkerModeController : MonoBehaviour
    {
        [SerializeField] private int pointsPerPickup = 10;
        [SerializeField] private int bonusPerRightBin = 15;

        private int _points, _collected, _sortedRight;
        private Text _hud, _gain;
        private ScannerAndSortingUI _sorting;

        private const string PrefKey = "remedina.worker.points";

        private void OnEnable()
        {
            GameEvents.OnWasteScanned += OnCollected;
            GameEvents.OnWasteSorted += OnSorted;
        }

        private void OnDisable()
        {
            GameEvents.OnWasteScanned -= OnCollected;
            GameEvents.OnWasteSorted -= OnSorted;
        }

        private void Start()
        {
            RM.Ensure();
            RM.S.Role = "worker"; RM.S.Save();
            _points = PlayerPrefs.GetInt(PrefKey, 0);
            MedinaRig.SkipHerStartScreen();
            MedinaRig.SetWorkerAvatar(RM.S.AvatarGender);
            StartCoroutine(Late());
            BuildUi();
            Refresh();
            UiKit.Toast((RM.S.AvatarGender == "female" ? "Worker (she)" : "Worker (he)") + ": collect waste [E / tap], then sort it in the right bin", 4f);
        }

        private IEnumerator Late()
        {
            yield return null; yield return null;
            MedinaRig.SkipHerStartScreen();
            MedinaRig.SetWorkerAvatar(RM.S.AvatarGender);
            MedinaRig.HideHudObjects("ObjectivePill");
            _sorting = FindAnyObjectByType<ScannerAndSortingUI>();
        }

        private void BuildUi()
        {
            var c = UiKit.Canvas("W_WorkerUI", 30);
            var box = S1Kit.Box(c.transform, S1Kit.Card, new Vector2(0.5f, 1f), new Vector2(0, -96), new Vector2(1000, 120), "WorkerHud");
            box.raycastTarget = false;
            _hud = UiKit.Label(box.transform, "", 38, TextAnchor.MiddleCenter, Color.white);
            _gain = UiKit.Label(c.transform, "", 46, TextAnchor.MiddleCenter, S1Kit.Green);
            UiKit.Place(_gain.rectTransform, new Vector2(0.5f, 0f), new Vector2(0, 200), new Vector2(1200, 70));
            _gain.gameObject.AddComponent<Outline>().effectColor = Color.black;
            UiKit.Button(c.transform, "Roles", () => SceneFlow.Go(SceneFlow.S1), new Vector2(0f, 0f), new Vector2(30, 300), new Vector2(220, 110), new Color(0, 0, 0, 0.6f));
        }

        private void Refresh()
        {
            _hud.text = "Worker · " + _points + " pts   ·   collected " + _collected + "   ·   right bin " + _sortedRight;
        }

        private void Gain(int pts, string why)
        {
            _points += pts;
            PlayerPrefs.SetInt(PrefKey, _points);
            _gain.text = "+" + pts + " pts  " + why;
            StopCoroutine(nameof(ClearGain)); StartCoroutine(nameof(ClearGain));
            Refresh();
        }

        private IEnumerator ClearGain() { yield return new WaitForSeconds(2.5f); _gain.text = ""; }

        private float _lastCollect = -10f;

        private void OnCollected(WasteScanResult r)
        {
            // one pickup can raise the scan event several times (her bridges): count it once
            if (Time.unscaledTime - _lastCollect < 1.0f) return;
            _lastCollect = Time.unscaledTime;
            _collected++;
            Gain(pointsPerPickup, "collected " + r.Category);
            StartCoroutine(OpenSortFor(r.Category));
        }

        /// <summary>Opens her sorting mini-game on the collected category (private StartRound via reflection; falls back to her public API).</summary>
        private IEnumerator OpenSortFor(WasteType type)
        {
            yield return new WaitForSeconds(0.4f);
            if (_sorting == null) _sorting = FindAnyObjectByType<ScannerAndSortingUI>();
            if (_sorting == null) yield break;
            var bf = BindingFlags.Instance | BindingFlags.NonPublic;
            var t = typeof(ScannerAndSortingUI);
            t.GetField("_hasScannedItem", bf)?.SetValue(_sorting, true);
            t.GetField("_lastScannedCategory", bf)?.SetValue(_sorting, type);
            _sorting.OpenSortingChallenge();
        }

        private IEnumerator CloseSortLater()
        {
            yield return new WaitForSeconds(1.4f);
            if (_sorting == null) yield break;
            var f = typeof(ScannerAndSortingUI).GetField("_sortingPanel", BindingFlags.Instance | BindingFlags.NonPublic);
            var panel = f != null ? f.GetValue(_sorting) as GameObject : null;
            if (panel != null) panel.SetActive(false);
        }

        private void OnSorted(WasteType type, bool ok, int pts)
        {
            StartCoroutine(CloseSortLater());
            if (ok)
            {
                _sortedRight++;
                Gain(bonusPerRightBin, "bonus: right bin (" + type + ")");
                MusicPlayer.Success();
            }
            else
            {
                MusicPlayer.Fail();
                UiKit.Toast("Wrong bin — " + type + " goes elsewhere. Next time!");
            }
        }
    }
}
