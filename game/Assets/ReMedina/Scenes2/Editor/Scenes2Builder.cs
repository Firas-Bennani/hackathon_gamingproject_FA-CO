// ReMedina — editor builder for S4_Villain, S5_Boss, S6_Victory, S7_Rewards (copies of Amal's MedinaStreet, her gameplay roots disabled, our controller added)
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace ReMedina.Scenes2.EditorTools
{
    public static class Scenes2Builder
    {
        const string Src = "Assets/ReLoopTN/Scenes/MedinaStreet.unity";
        const string Dir = "Assets/ReMedina/Scenes/";
        public static readonly string[] ScenePaths = { Dir + "S4_Villain.unity", Dir + "S5_Boss.unity", Dir + "S6_Victory.unity", Dir + "S7_Rewards.unity" };

        // Roots of MedinaStreet that run Amal's sandbox gameplay; disabled in our copies (kept, never deleted).
        static readonly string[] GameplayRoots = { "WasteSpawnSystem", "Dev2_HUDManager", "ReLoopSquadPlayer", "HandoverZones" };

        [MenuItem("ReMedina/Scenes2/Build S4-S7")]
        public static string BuildAll()
        {
            var log = new List<string>();
            log.Add(Build("S4_Villain", 0.3f, false, false, SetupS4));
            log.Add(Build("S5_Boss", 0.2f, false, false, SetupS5));
            log.Add(Build("S6_Victory", 0.15f, true, false, SetupS6));
            log.Add(Build("S7_Rewards", 1.0f, true, true, SetupS7));
            AddToBuildSettings();
            return string.Join("\n", log);
        }

        static string Build(string name, float restoration, bool keepPopulation, bool hidePlayer, System.Action<GameObject> setup)
        {
            string path = Dir + name + ".unity";
            if (File.Exists(path))
            {
                // overwrite in place so the scene keeps its GUID (build list + git stay stable)
                File.Copy(Src, path, true);
                AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceUpdate);
            }
            else if (!AssetDatabase.CopyAsset(Src, path)) return name + ": copy FAILED";
            var scene = EditorSceneManager.OpenScene(path, OpenSceneMode.Single);

            foreach (var root in scene.GetRootGameObjects())
            {
                if (System.Array.IndexOf(GameplayRoots, root.name) >= 0) root.SetActive(false);
                if (root.name == "Dev2Population" && !keepPopulation) root.SetActive(false);
                if (root.name == "Player_MaleCitizen" && hidePlayer) root.SetActive(false);
            }
            foreach (var mb in Object.FindObjectsByType<MonoBehaviour>(FindObjectsInactive.Include, FindObjectsSortMode.None))
            {
                string t = mb.GetType().Name;
                if (t == "PlayerInteractionDetector" || t == "HeatwaveWorldController" || t == "Dev2WorldBridge" || t == "CitizenProgressionSystem")
                    mb.enabled = false;
                if (t == "ThirdPersonCameraController" && hidePlayer) mb.enabled = false;
                if (t == "MedinaEnvironmentController")
                {
                    var so = new SerializedObject(mb);
                    var p = so.FindProperty("restorationProgress");
                    if (p != null) p.floatValue = restoration;
                    var h = so.FindProperty("heatLevel");
                    if (h != null) h.enumValueIndex = 0; // Normal
                    so.ApplyModifiedPropertiesWithoutUndo();
                }
            }

            if (!hidePlayer) AddPlayer(scene);
            var ctrl = new GameObject(name + "_Controller");
            setup(ctrl);
            EditorSceneManager.MarkSceneDirty(scene);
            EditorSceneManager.SaveScene(scene);
            return name + ": OK";
        }

        const string RigPrefab = "Assets/ReMedina/Characters/ReMedina.PlayerRig.prefab";

        /// game-systems' PlayerRig (chosen avatar, human-like motion, joystick) at Amal's PlayerSpawnPoint;
        /// fallback: re-enable Amal's Player_MaleCitizen (disabled in her scene).
        static void AddPlayer(UnityEngine.SceneManagement.Scene scene)
        {
            Transform spawn = null; GameObject citizen = null;
            foreach (var r in scene.GetRootGameObjects())
            {
                if (r.name == "PlayerSpawnPoint") spawn = r.transform;
                if (r.name == "Player_MaleCitizen") citizen = r;
            }
            var rigPrefab = Load<GameObject>(RigPrefab);
            if (rigPrefab != null)
            {
                var rig = (GameObject)PrefabUtility.InstantiatePrefab(rigPrefab, scene);
                if (spawn != null) { rig.transform.position = spawn.position; rig.transform.rotation = spawn.rotation; }
            }
            else if (citizen != null) citizen.SetActive(true);
        }

        static T Load<T>(string p) where T : Object => AssetDatabase.LoadAssetAtPath<T>(p);

        static void SetupS4(GameObject go)
        {
            var c = go.AddComponent<VillainSceneController>();
            c.spiritPrefabs = new[] { Load<GameObject>("Assets/Dev2/Pollueurs/Prefabs/Plastikor.prefab"), Load<GameObject>("Assets/Dev2/Pollueurs/Prefabs/Canetor.prefab") };
            c.binPrefab = Load<GameObject>("Assets/Dustbin/Prefabs/Dustbin.prefab");
            c.kinds = new[]
            {
                new VillainSceneController.WasteKind { id = "pet", label = "PLASTIQUE", wastePrefab = Load<GameObject>("Assets/ReLoopTN/Prefabs/Waste/Waste_PET.prefab"), binMaterial = Load<Material>("Assets/Dev2/Materials/M_BinBody_PET.mat") },
                new VillainSceneController.WasteKind { id = "can", label = "CANETTES", wastePrefab = Load<GameObject>("Assets/ReLoopTN/Prefabs/Waste/Waste_Aluminium.prefab"), binMaterial = Load<Material>("Assets/Dev2/Materials/M_BinBody_ALU.mat") },
                new VillainSceneController.WasteKind { id = "cardboard", label = "CARTON", wastePrefab = Load<GameObject>("Assets/ReLoopTN/Prefabs/Waste/Waste_Cardboard.prefab"), binMaterial = Load<Material>("Assets/Dev2/Materials/M_BinBody_CARTON.mat") },
            };
        }

        static void SetupS5(GameObject go)
        {
            var c = go.AddComponent<BossSceneController>();
            c.bossPrefab = Load<GameObject>("Assets/Dev2/Pollueurs/Prefabs/PlasticMonster.prefab");
        }

        static void SetupS6(GameObject go)
        {
            var c = go.AddComponent<VictorySceneController>();
            c.restoredProfile = Load<ReLoopTN.Environment.MedinaEnvironmentProfile>("Assets/ReLoopTN/Settings/Medina_Profile_Restored.asset");
            var walkers = new List<GameObject>();
            foreach (var n in new[] { "NPC_YoungAdult_Female", "NPC_Elderly_Male", "NPC_Child_Male", "NPC_MiddleAged_Female", "NPC_Teenager_Male", "NPC_YoungAdult_Male", "NPC_Elderly_Female", "NPC_Child_Female" })
            {
                var p = Load<GameObject>("Assets/Dev2/Characters/Prefabs/NPCs/" + n + ".prefab");
                if (p != null) walkers.Add(p);
            }
            c.walkerPrefabs = walkers.ToArray();
        }

        static void SetupS7(GameObject go)
        {
            go.AddComponent<RewardsSceneController>();
        }

        /// Adds S4–S7 (keeps existing order; game-systems sets the final order) and refreshes their GUIDs.
        /// Unity ignores an update that only changes the GUID of an existing path, so clear our entries first.
        public static void AddToBuildSettings()
        {
            var order = new List<string>();
            foreach (var s in EditorBuildSettings.scenes) order.Add(s.path);
            foreach (var p in ScenePaths) if (!order.Contains(p)) order.Add(p);
            var others = new List<EditorBuildSettingsScene>(EditorBuildSettings.scenes);
            others.RemoveAll(s => System.Array.IndexOf(ScenePaths, s.path) >= 0);
            EditorBuildSettings.scenes = others.ToArray();
            var enabled = new Dictionary<string, bool>();
            foreach (var s in others) enabled[s.path] = s.enabled;
            var list = new List<EditorBuildSettingsScene>();
            foreach (var p in order) list.Add(new EditorBuildSettingsScene(p, !enabled.ContainsKey(p) || enabled[p]));
            EditorBuildSettings.scenes = list.ToArray();
        }
    }
}
