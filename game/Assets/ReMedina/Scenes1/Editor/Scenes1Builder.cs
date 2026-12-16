// ReMedina — editor builder for game-scenes-1: (re)creates S1_RoleSelect, S2_Intro, S3_Neighbourhood, W_WorkerMode
// (S2/S3/W are copies of Amal's MedinaStreet; her scene is never modified) and wires prefab references.
using System.Collections.Generic;
using System.IO;
using ReMedina.Scenes1;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace ReMedina.Scenes1.EditorTools
{
    public static class Scenes1Builder
    {
        const string Medina = "Assets/ReLoopTN/Scenes/MedinaStreet.unity";
        const string Dir = "Assets/ReMedina/Scenes/";
        const string ArtDir = "Assets/ReMedina/Scenes1/Art";
        static Vector3 CollectionPointPos => new Vector3(3f, 0f, 32f);

        [MenuItem("ReMedina/Scenes1/Build all (S1, S2, S3, W)")]
        public static void BuildAll()
        {
            BuildS1(); BuildS2(); BuildS3(); BuildW();
            AddToBuildList();
            Debug.Log("[ReMedina] Scenes1 built");
        }

        static T Load<T>(string path) where T : Object
        {
            var a = AssetDatabase.LoadAssetAtPath<T>(path);
            if (a == null) Debug.LogWarning("[ReMedina] missing asset " + path);
            return a;
        }

        static void Set(Object target, string field, Object value)
        {
            var so = new SerializedObject(target);
            var p = so.FindProperty(field);
            if (p == null) { Debug.LogWarning("[ReMedina] no field " + field + " on " + target); return; }
            p.objectReferenceValue = value;
            so.ApplyModifiedPropertiesWithoutUndo();
        }

        static void SetArray(Object target, string field, IList<Object> values)
        {
            var so = new SerializedObject(target);
            var p = so.FindProperty(field);
            p.arraySize = values.Count;
            for (int i = 0; i < values.Count; i++) p.GetArrayElementAtIndex(i).objectReferenceValue = values[i];
            so.ApplyModifiedPropertiesWithoutUndo();
        }

        static T Holder<T>(string name) where T : Component
        {
            var go = GameObject.Find(name) ?? new GameObject(name);
            var c = go.GetComponent<T>();
            return c != null ? c : go.AddComponent<T>();
        }

        static void CopyMedina(string scenePath, bool overwrite)
        {
            if (overwrite || !File.Exists(scenePath))
            {
                AssetDatabase.DeleteAsset(scenePath);
                AssetDatabase.CopyAsset(Medina, scenePath);
            }
            EditorSceneManager.OpenScene(scenePath, OpenSceneMode.Single);
        }

        static void HerHudNoStartScreen()
        {
            var hud = Object.FindAnyObjectByType<ReLoopTN.Dev2.Dev2GameplayHUD>();
            if (hud == null) return;
            var so = new SerializedObject(hud);
            so.FindProperty("showProfileScreenOnStart").boolValue = false;
            so.ApplyModifiedPropertiesWithoutUndo();
        }

        static GameObject Male => Load<GameObject>("Assets/Dev2/Characters/Prefabs/NPCs/NPC_YoungAdult_Male.prefab");
        static GameObject Female => Load<GameObject>("Assets/Dev2/Characters/Prefabs/CitizenFemale.prefab");

        // ---------------- S1
        public static void BuildS1()
        {
            var scene = EditorSceneManager.NewScene(NewSceneSetup.DefaultGameObjects, NewSceneMode.Single);
            var cam = Camera.main;
            if (cam != null) { cam.clearFlags = CameraClearFlags.SolidColor; cam.backgroundColor = new Color(0.1f, 0.12f, 0.14f); }
            var r = Holder<RoleSelectScreen>("S1_RoleSelect");
            Set(r, "maleWorkerPrefab", Load<GameObject>("Assets/Dev2/Characters/Prefabs/MaleWorker.prefab"));
            Set(r, "femaleWorkerPrefab", Load<GameObject>("Assets/Dev2/Characters/Prefabs/FemaleWorker.prefab"));
            EditorSceneManager.SaveScene(scene, Dir + "S1_RoleSelect.unity");
        }

        // ---------------- S2
        public static void BuildS2()
        {
            CopyMedina(Dir + "S2_Intro.unity", true);
            foreach (var n in new[] { "ReLoopSquadPlayer", "Dev2_HUDManager", "Player_MaleCitizen" })
            {
                var g = GameObject.Find(n);
                if (g != null) g.SetActive(false);
            }
            var ic = Holder<IntroCinematic>("IntroDirector");
            Set(ic, "maleCitizenPrefab", Male);
            Set(ic, "femaleCitizenPrefab", Female);
            var litter = new List<Object>();
            foreach (var p in new[] {
                "Bottles/Crushed/Prefab_SodaBottle_L_Crushed", "Bottles/Crushed/Prefab_SodaCan_Crushed1", "Bottles/Crushed/Prefab_WaterBottle_L_Crushed",
                "Bottles/Prefab_BeerBottle", "Bottles/Prefab_CoffeeCup", "Bottles/Prefab_SodaCan_2", "Food/Prefab_Applecore", "Food/Prefab_Pizza",
                "FooDContainer/Prefab_BurgerBox_Cracked", "FooDContainer/Prefab_Pizzabox" })
            {
                var a = Load<GameObject>("Assets/URP_WasteOvergrowth_SA/Prefabs/" + p + ".prefab");
                if (a != null) litter.Add(a);
            }
            foreach (var guid in AssetDatabase.FindAssets("t:Prefab", new[] { "Assets/URP_WasteOvergrowth_SA/Prefabs" }))
            {
                string path = AssetDatabase.GUIDToAssetPath(guid);
                if ((path.Contains("TrashBag") || path.Contains("Bag") || path.Contains("Paper") || path.Contains("Box")) && litter.Count < 18)
                    litter.Add(AssetDatabase.LoadAssetAtPath<GameObject>(path));
            }
            SetArray(ic, "litterPrefabs", litter);
            Set(ic, "fliesPrefab", Load<GameObject>("Assets/URP_WasteOvergrowth_SA/Prefabs/Flies.prefab"));
            Set(ic, "smokeMaterial", SmokeMaterial());
            EditorSceneManager.SaveScene(EditorSceneManager.GetActiveScene());
        }

        static Material SmokeMaterial()
        {
            string matPath = ArtDir + "/M_BlackSmoke.mat";
            var existing = AssetDatabase.LoadAssetAtPath<Material>(matPath);
            if (existing != null) return existing;
            if (!AssetDatabase.IsValidFolder(ArtDir)) AssetDatabase.CreateFolder("Assets/ReMedina/Scenes1", "Art");
            string texPath = ArtDir + "/SoftPuff.png";
            var tex = new Texture2D(128, 128, TextureFormat.RGBA32, false);
            for (int y = 0; y < 128; y++)
                for (int x = 0; x < 128; x++)
                {
                    float d = Vector2.Distance(new Vector2(x, y), new Vector2(63.5f, 63.5f)) / 64f;
                    float a = Mathf.Clamp01(1f - d); a = a * a * (3 - 2 * a);
                    a *= 0.75f + 0.25f * Mathf.PerlinNoise(x * 0.08f, y * 0.08f);
                    tex.SetPixel(x, y, new Color(1, 1, 1, a));
                }
            File.WriteAllBytes(texPath, tex.EncodeToPNG());
            AssetDatabase.ImportAsset(texPath);
            var imp = (TextureImporter)AssetImporter.GetAtPath(texPath);
            imp.alphaIsTransparency = true; imp.mipmapEnabled = false; imp.SaveAndReimport();
            var shader = Shader.Find("Universal Render Pipeline/Particles/Unlit");
            var mat = new Material(shader);
            mat.SetTexture("_BaseMap", AssetDatabase.LoadAssetAtPath<Texture2D>(texPath));
            mat.SetFloat("_Surface", 1); // transparent
            mat.SetFloat("_Blend", 0);   // alpha
            mat.SetOverrideTag("RenderType", "Transparent");
            mat.SetInt("_SrcBlend", (int)UnityEngine.Rendering.BlendMode.SrcAlpha);
            mat.SetInt("_DstBlend", (int)UnityEngine.Rendering.BlendMode.OneMinusSrcAlpha);
            mat.SetInt("_ZWrite", 0);
            mat.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
            mat.renderQueue = 3000;
            AssetDatabase.CreateAsset(mat, matPath);
            return mat;
        }

        // ---------------- S3
        public static void BuildS3()
        {
            CopyMedina(Dir + "S3_Neighbourhood.unity", false);
            HerHudNoStartScreen();
            var m = Holder<NeighbourhoodMission>("ReMedinaMission");
            Set(m, "maleCitizenPrefab", Male);
            Set(m, "femaleCitizenPrefab", Female);
            var pol = new List<Object>();
            foreach (var n in new[] { "Plastikor", "Canetor", "Verrax", "Kartonix", "Organox" })
            {
                var a = Load<GameObject>("Assets/Dev2/Pollueurs/Prefabs/" + n + ".prefab");
                if (a != null) pol.Add(a);
            }
            SetArray(m, "pollueurPrefabs", pol);
            Set(m, "collectionPointPrefab", Load<GameObject>("Assets/Dev2/Props/MicroPoint/MicroPoint.prefab"));
            var cpGo = GameObject.Find("ReMedinaMission/CollectionPoint");
            if (cpGo == null) { cpGo = new GameObject("CollectionPoint"); cpGo.transform.SetParent(m.transform, false); }
            cpGo.transform.position = CollectionPointPos;
            Set(m, "collectionPoint", cpGo.transform);
            EditorSceneManager.SaveScene(EditorSceneManager.GetActiveScene());
        }

        // ---------------- W
        public static void BuildW()
        {
            CopyMedina(Dir + "W_WorkerMode.unity", false);
            HerHudNoStartScreen();
            Holder<WorkerModeController>("ReMedinaWorkerMode");
            EditorSceneManager.SaveScene(EditorSceneManager.GetActiveScene());
        }

        static void AddToBuildList()
        {
            var list = new List<EditorBuildSettingsScene>(EditorBuildSettings.scenes);
            foreach (var n in new[] { "S1_RoleSelect", "S2_Intro", "S3_Neighbourhood", "W_WorkerMode" })
            {
                string p = Dir + n + ".unity";
                if (!list.Exists(s => s.path == p)) list.Add(new EditorBuildSettingsScene(p, true));
            }
            EditorBuildSettings.scenes = list.ToArray();
        }
    }
}
