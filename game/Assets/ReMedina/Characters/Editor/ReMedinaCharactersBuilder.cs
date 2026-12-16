// ReMedina — editor tool: builds the avatar prefab variants (citizen/worker x male/female) from Amal's ReLoopTN
// citizens and the drop-in ReMedina.PlayerRig prefab. Menu: ReMedina/Build Character Prefabs.
using System.IO;
using UnityEditor;
using UnityEngine;

namespace ReMedina.EditorTools
{
    public static class ReMedinaCharactersBuilder
    {
        const string Src = "Assets/ReLoopTN/Prefabs/Characters/";
        const string Dst = "Assets/ReMedina/Characters/";
        const string Mat = Dst + "Materials/";

        [MenuItem("ReMedina/Build Character Prefabs")]
        public static string Build()
        {
            Directory.CreateDirectory(Mat);
            var vest = AssetDatabase.LoadAssetAtPath<Material>("Assets/Dev2/Materials/M_HighVisVest.mat") ?? MakeMat("M_RM_HiVis", new Color(1f, 0.55f, 0.05f));
            var scarfF = MakeMat("M_RM_Headscarf", new Color(0.55f, 0.12f, 0.28f));
            var scarfW = MakeMat("M_RM_HeadscarfWorker", new Color(0.12f, 0.35f, 0.55f));
            var stripe = MakeMat("M_RM_ReflectStripe", new Color(0.85f, 0.88f, 0.9f));
            var trousers = MakeMat("M_RM_WorkTrousers", new Color(0.16f, 0.2f, 0.28f));

            var cm = Variant("MaleCitizen", "RM_Citizen_Male", null);
            var cf = Variant("FemaleCitizen", "RM_Citizen_Female", go => Headscarf(go, scarfF, false));
            var wm = Variant("MaleCitizen", "RM_Worker_Male", go => Worker(go, vest, stripe, trousers));
            var wf = Variant("FemaleCitizen", "RM_Worker_Female", go => { Worker(go, vest, stripe, trousers); Headscarf(go, scarfW, true); });

            // drop-in rig
            var rigGo = new GameObject("ReMedina.PlayerRig");
            var rig = rigGo.AddComponent<PlayerRig>();
            rig.citizenMale = cm; rig.citizenFemale = cf; rig.workerMale = wm; rig.workerFemale = wf;
            PrefabUtility.SaveAsPrefabAsset(rigGo, Dst + "ReMedina.PlayerRig.prefab");
            Object.DestroyImmediate(rigGo);
            AssetDatabase.SaveAssets();
            return "built 4 avatars + ReMedina.PlayerRig";
        }

        static Material MakeMat(string name, Color c)
        {
            string p = Mat + name + ".mat";
            var m = AssetDatabase.LoadAssetAtPath<Material>(p);
            if (m != null) return m;
            m = new Material(Shader.Find("Universal Render Pipeline/Lit"));
            m.SetColor("_BaseColor", c); m.color = c; m.SetFloat("_Smoothness", 0.25f);
            AssetDatabase.CreateAsset(m, p);
            return m;
        }

        static GameObject Variant(string src, string dst, System.Action<GameObject> edit)
        {
            var srcPrefab = AssetDatabase.LoadAssetAtPath<GameObject>(Src + src + ".prefab");
            var inst = (GameObject)PrefabUtility.InstantiatePrefab(srcPrefab);
            inst.name = dst;
            edit?.Invoke(inst);
            if (inst.GetComponent<HumanMotion>() == null) inst.AddComponent<HumanMotion>();
            var saved = PrefabUtility.SaveAsPrefabAsset(inst, Dst + dst + ".prefab");
            Object.DestroyImmediate(inst);
            return saved;
        }

        static Transform Find(GameObject go, string n)
        {
            foreach (var t in go.GetComponentsInChildren<Transform>(true)) if (t.name == n) return t;
            return null;
        }

        static void Paint(GameObject go, string part, Material m)
        {
            foreach (var t in go.GetComponentsInChildren<Transform>(true))
                if (t.name == part) foreach (var r in t.GetComponentsInChildren<Renderer>(true)) if (t == r.transform || r.transform.parent == t) r.sharedMaterial = m;
        }

        static void Worker(GameObject go, Material vest, Material stripe, Material trousers)
        {
            Paint(go, "Jacket", vest); Paint(go, "FrontTee", vest);
            foreach (var n in new[] { "Backpack", "PackCrest", "RecycleBadge", "CapLogo" }) { var t = Find(go, n); if (t) t.gameObject.SetActive(false); }
            var jacket = Find(go, "Jacket");
            if (jacket != null)
            {
                var b = jacket.GetComponent<Renderer>() ? jacket.GetComponent<Renderer>().bounds : new Bounds(jacket.position, Vector3.one * 0.4f);
                for (int i = 0; i < 2; i++)
                {
                    var s = GameObject.CreatePrimitive(PrimitiveType.Cube);
                    Object.DestroyImmediate(s.GetComponent<Collider>());
                    s.name = "ReflectStripe" + i;
                    s.transform.SetParent(jacket.parent, true);
                    s.transform.position = new Vector3(b.center.x, b.min.y + b.size.y * (0.3f + 0.3f * i), b.center.z);
                    s.transform.rotation = jacket.rotation;
                    s.transform.localScale = Vector3.one;
                    var ls = s.transform.lossyScale;
                    s.transform.localScale = new Vector3(b.size.x * 1.04f / ls.x, 0.045f / ls.y, b.size.z * 1.04f / ls.z);
                    s.GetComponent<Renderer>().sharedMaterial = stripe;
                }
            }
            foreach (var leg in new[] { "Leg_L", "Leg_R" })
            {
                var t = Find(go, leg);
                if (t != null) foreach (var r in t.GetComponentsInChildren<Renderer>(true)) if (r.name == "Limb") r.sharedMaterial = trousers;
            }
        }

        static void Headscarf(GameObject go, Material m, bool hideHair)
        {
            var cr = Find(go, "Cranium");
            if (cr == null) return;
            var rend = cr.GetComponent<Renderer>();
            Bounds b = rend != null ? rend.bounds : new Bounds(cr.position, Vector3.one * 0.25f);
            foreach (var n in new[] { "HairCrown", "Ponytail", "EcoHeadband" }) { var t = Find(go, n); if (t && hideHair) t.gameObject.SetActive(false); }
            var s = GameObject.CreatePrimitive(PrimitiveType.Sphere);
            Object.DestroyImmediate(s.GetComponent<Collider>());
            s.name = "Headscarf";
            s.transform.SetParent(cr.parent, true);
            s.transform.position = b.center + new Vector3(0, b.size.y * 0.06f, 0) - cr.forward * b.size.z * 0.2f;
            s.transform.rotation = cr.rotation;
            s.transform.localScale = Vector3.one;
            var ls = s.transform.lossyScale;
            s.transform.localScale = new Vector3(b.size.x * 1.16f / ls.x, b.size.y * 1.16f / ls.y, b.size.z * 1.05f / ls.z);
            s.GetComponent<Renderer>().sharedMaterial = m;
            // drape on the neck/shoulders
            var d = GameObject.CreatePrimitive(PrimitiveType.Cylinder);
            Object.DestroyImmediate(d.GetComponent<Collider>());
            d.name = "HeadscarfDrape";
            d.transform.SetParent(cr.parent, true);
            d.transform.position = new Vector3(b.center.x, b.min.y - b.size.y * 0.05f, b.center.z) - cr.forward * b.size.z * 0.05f;
            d.transform.rotation = cr.rotation;
            d.transform.localScale = Vector3.one;
            ls = d.transform.lossyScale;
            d.transform.localScale = new Vector3(b.size.x * 1.05f / ls.x, b.size.y * 0.22f / ls.y, b.size.z * 1.05f / ls.z);
            d.GetComponent<Renderer>().sharedMaterial = m;
        }
    }
}
