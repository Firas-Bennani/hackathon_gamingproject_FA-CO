// ReMedina — helpers for the scenes copied from Amal's MedinaStreet (S3, W): find her player controller, skip her start
// screen, swap the player avatar (worker male/female or citizen visual), hide HUD bits that clash with ours.
using System.Reflection;
using ReLoopTN.Dev2;
using ReLoopTN.Shared;
using UnityEngine;

namespace ReMedina.Scenes1
{
    public static class MedinaRig
    {
        public static ReLoopSquadSandboxController Ctrl => Object.FindAnyObjectByType<ReLoopSquadSandboxController>();

        /// <summary>Closes Amal's start/profile screens (they block gameplay input).</summary>
        public static void SkipHerStartScreen()
        {
            var p = Object.FindAnyObjectByType<ProfileAndIntroUI>();
            if (p != null && p.IsBlockingGameplay) p.DismissStartAndProfile();
        }

        public static void SetWorkerAvatar(string gender)
        {
            var c = Ctrl;
            if (c == null) return;
            c.SetWorkerGender(gender == "female" ? WorkerGender.Female : WorkerGender.Male);
        }

        /// <summary>Replaces the worker rigs of her player with a citizen visual (her Dev2 citizen prefabs), keeping her
        /// controller and procedural motion. Uses reflection on two private fields (no change to her script).</summary>
        public static void SetCitizenAvatar(string gender, GameObject malePrefab, GameObject femalePrefab)
        {
            var c = Ctrl;
            if (c == null) return;
            var prefab = gender == "female" ? femalePrefab : malePrefab;
            if (prefab == null) { SetWorkerAvatar(gender); return; }

            Vector3 lp = Vector3.zero; Quaternion lr = Quaternion.identity; bool found = false;
            foreach (Transform child in c.transform)
            {
                if (child.GetComponent<ProceduralCharacterMotion>() == null) continue;
                if (!found) { lp = child.localPosition; lr = child.localRotation; found = true; }
                child.gameObject.SetActive(false);
            }
            var vis = S1Kit.InstantiateVisual(prefab, c.transform, lp, lr,
                typeof(CivilianNpcController), typeof(BarbechaWorkerAI), typeof(CharacterController), typeof(Rigidbody), typeof(Collider));
            vis.name = "CitizenRig";
            var t = typeof(ReLoopSquadSandboxController);
            var bf = BindingFlags.Instance | BindingFlags.NonPublic;
            t.GetField("maleWorkerRig", bf)?.SetValue(c, vis);
            t.GetField("femaleWorkerRig", bf)?.SetValue(c, vis);
            c.SetWorkerGender(gender == "female" ? WorkerGender.Female : WorkerGender.Male);
        }

        /// <summary>Hides (CanvasGroup alpha 0) UI objects (by exact name) built by her HUD, e.g. the daily-missions card.</summary>
        public static int HideHudObjects(params string[] names)
        {
            int n = 0;
            foreach (var rt in Object.FindObjectsByType<RectTransform>(FindObjectsInactive.Include))
                foreach (var name in names)
                    if (rt.name == name)
                    {
                        // her HUD re-activates some of these every frame: make them invisible instead of inactive
                        var cg = rt.GetComponent<CanvasGroup>();
                        if (cg == null) cg = rt.gameObject.AddComponent<CanvasGroup>();
                        cg.alpha = 0f; cg.blocksRaycasts = false; cg.interactable = false;
                        n++;
                    }
            return n;
        }

        public static Vector3 PlayerPos => Ctrl != null ? Ctrl.transform.position : Vector3.zero;
    }
}
