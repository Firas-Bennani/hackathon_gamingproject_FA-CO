// ReMedina — scene navigation with fade (SceneFlow.Go) and the full-screen ScreenFader.
using System;
using System.Collections;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityEngine.UI;

namespace ReMedina
{
    public static class SceneFlow
    {
        public const string S1 = "S1_RoleSelect", S2 = "S2_Intro", S3 = "S3_Neighbourhood", S4 = "S4_Villain",
                            S5 = "S5_Boss", S6 = "S6_Victory", S7 = "S7_Rewards", Worker = "W_WorkerMode";

        public static bool Busy { get; internal set; }

        /// <summary>Fade out, load the scene by name (must be in Build Settings), fade in.</summary>
        public static void Go(string sceneName)
        {
            RM.Ensure();
            if (Busy) return;
            if (!Application.CanStreamedLevelBeLoaded(sceneName))
            {
                Debug.LogError("[ReMedina] scene not in build list: " + sceneName);
                UiKit.Toast("Scene missing: " + sceneName);
                return;
            }
            RM.Api.StartCoroutine(Run(sceneName));
        }

        private static IEnumerator Run(string sceneName)
        {
            Busy = true;
            yield return ScreenFader.I.Fade(1f, 0.35f);
            var op = SceneManager.LoadSceneAsync(sceneName);
            while (op != null && !op.isDone) yield return null;
            yield return null;
            Busy = false;
            yield return ScreenFader.I.Fade(0f, 0.4f);
        }

        /// <summary>Next scene in the citizen loop (S7 -> S3 = new week).</summary>
        public static string Next(string current)
        {
            switch (current)
            {
                case S1: return S2;
                case S2: return S3;
                case S3: return S4;
                case S4: return S5;
                case S5: return S6;
                case S6: return S7;
                case S7: return S3;
                default: return S1;
            }
        }

        /// <summary>Collaborator role: opens the dashboard in the browser.</summary>
        public static void OpenDashboard() => Application.OpenURL(RM.S.ServerUrl + "/dashboard/");
    }

    public class ScreenFader : MonoBehaviour
    {
        public static ScreenFader I { get; private set; }
        private Image _img;

        private void Awake()
        {
            I = this;
            var c = UiKit.Canvas("ReMedinaFader", 1000, transform);
            _img = UiKit.Panel(c.transform, new Color(0, 0, 0, 0), "Fade");
            _img.raycastTarget = false;
        }

        public IEnumerator Fade(float target, float seconds)
        {
            _img.raycastTarget = target > 0.5f;
            float start = _img.color.a, t = 0;
            while (t < seconds)
            {
                t += Time.unscaledDeltaTime;
                _img.color = new Color(0, 0, 0, Mathf.Lerp(start, target, t / seconds));
                yield return null;
            }
            _img.color = new Color(0, 0, 0, target);
            _img.raycastTarget = target > 0.5f;
        }
    }
}
