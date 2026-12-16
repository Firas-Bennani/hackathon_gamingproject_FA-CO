// ReMedina — editor build helpers: player settings (landscape, IL2CPP ARM64, HTTP allowed), build scene list, Android/Windows builds.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEngine;

namespace ReMedina.EditorTools
{
    public static class ReMedinaBuildMenu
    {
        [MenuItem("ReMedina/Apply Player Settings")] public static void Apply() => ReMedinaBuild.ApplyPlayerSettings();
        [MenuItem("ReMedina/Set Build Scene List")] public static void Scenes() => ReMedinaBuild.SetBuildScenes();
        [MenuItem("ReMedina/Build Android APK")] public static void Android() => ReMedinaBuild.BuildAndroid();
        [MenuItem("ReMedina/Build Windows")] public static void Windows() => ReMedinaBuild.BuildWindows();
    }
}

/// <summary>Global namespace so the command line is simply -executeMethod ReMedinaBuild.BuildAndroid.</summary>
public static class ReMedinaBuild
{
    // Fixed scene order: citizen loop S1..S7, worker mode, then Amal's scenes.
    public static readonly string[] OrderedScenes =
    {
        "Assets/ReMedina/Scenes/S1_RoleSelect.unity",
        "Assets/ReMedina/Scenes/S2_Intro.unity",
        "Assets/ReMedina/Scenes/S3_Neighbourhood.unity",
        "Assets/ReMedina/Scenes/S4_Villain.unity",
        "Assets/ReMedina/Scenes/S5_Boss.unity",
        "Assets/ReMedina/Scenes/S6_Victory.unity",
        "Assets/ReMedina/Scenes/S7_Rewards.unity",
        "Assets/ReMedina/Scenes/W_WorkerMode.unity",
        "Assets/ReLoopTN/Scenes/MedinaStreet.unity",
        "Assets/ReLoopTN/Scenes/PlayerTesting.unity",
        "Assets/Dev2/Scenes/CharactersAndNPCs.unity",
        "Assets/Dev2/Scenes/PollueursTesting.unity",
        "Assets/Dev2/Scenes/UISandbox.unity",
    };

    /// <summary>Repo root = parent of the Unity project folder (C:/ReMedina/repo).</summary>
    public static string RepoRoot => Path.GetFullPath(Path.Combine(Application.dataPath, "..", ".."));

    public static string[] ExistingScenes()
    {
        var list = new List<string>();
        foreach (var s in OrderedScenes) if (File.Exists(Path.Combine(Application.dataPath, "..", s))) list.Add(s);
        // any other ReMedina scene (e.g. extra copies) goes after the fixed list
        foreach (var guid in AssetDatabase.FindAssets("t:Scene", new[] { "Assets/ReMedina" }))
        {
            string p = AssetDatabase.GUIDToAssetPath(guid);
            if (p.Contains("/Characters/")) continue;   // preview scenes stay out of the build
            if (!list.Contains(p)) list.Insert(Math.Min(list.Count, 8), p);
        }
        return list.ToArray();
    }

    public static void SetBuildScenes()
    {
        var scenes = ExistingScenes();
        EditorBuildSettings.scenes = scenes.Select(s => new EditorBuildSettingsScene(s, true)).ToArray();
        Debug.Log("[ReMedina] build scenes:\n" + string.Join("\n", scenes));
    }

    public static void ApplyPlayerSettings()
    {
        PlayerSettings.companyName = "ReMedina";
        PlayerSettings.productName = "ReMedina";
        PlayerSettings.SetApplicationIdentifier(NamedBuildTarget.Android, "com.remedina.game");
        PlayerSettings.SetApplicationIdentifier(NamedBuildTarget.Standalone, "com.remedina.game");
        PlayerSettings.defaultInterfaceOrientation = UIOrientation.AutoRotation;
        PlayerSettings.allowedAutorotateToLandscapeLeft = true;
        PlayerSettings.allowedAutorotateToLandscapeRight = true;
        PlayerSettings.allowedAutorotateToPortrait = false;
        PlayerSettings.allowedAutorotateToPortraitUpsideDown = false;
        PlayerSettings.insecureHttpOption = InsecureHttpOption.AlwaysAllowed;   // HTTP to the laptop on the LAN
        PlayerSettings.SetScriptingBackend(NamedBuildTarget.Android, ScriptingImplementation.IL2CPP);
        PlayerSettings.Android.targetArchitectures = AndroidArchitecture.ARM64;
        // Min SDK 24 when this Unity supports it, otherwise the lowest it accepts.
        var min = Enum.GetValues(typeof(AndroidSdkVersions)).Cast<AndroidSdkVersions>().Where(v => (int)v > 0).ToList();
        var want = min.Where(v => (int)v >= 24).OrderBy(v => (int)v).FirstOrDefault();
        if ((int)want > 0) PlayerSettings.Android.minSdkVersion = want;
        PlayerSettings.Android.forceInternetPermission = true;
        PlayerSettings.Android.forceSDCardPermission = false;
        PlayerSettings.fullScreenMode = FullScreenMode.FullScreenWindow;
        PlayerSettings.defaultScreenWidth = 1920; PlayerSettings.defaultScreenHeight = 1080;
        PlayerSettings.resizableWindow = true;
        AssetDatabase.SaveAssets();
        Debug.Log("[ReMedina] player settings applied (minSdk " + PlayerSettings.Android.minSdkVersion + ")");
    }

    public static void BuildAndroid()
    {
        ApplyPlayerSettings();
        SetBuildScenes();
        string outDir = Path.Combine(RepoRoot, "builds");
        Directory.CreateDirectory(outDir);
        EditorUserBuildSettings.buildAppBundle = false;
        Build(BuildTarget.Android, Path.Combine(outDir, "ReMedina.apk"));
    }

    public static void BuildWindows()
    {
        ApplyPlayerSettings();
        SetBuildScenes();
        string outDir = Path.Combine(RepoRoot, "builds", "Windows");
        Directory.CreateDirectory(outDir);
        Build(BuildTarget.StandaloneWindows64, Path.Combine(outDir, "ReMedina.exe"));
    }

    private static void Build(BuildTarget target, string path)
    {
        var opts = new BuildPlayerOptions
        {
            scenes = ExistingScenes(),
            locationPathName = path,
            target = target,
            options = BuildOptions.None,
        };
        BuildReport r = BuildPipeline.BuildPlayer(opts);
        Debug.Log($"[ReMedina] build {target}: {r.summary.result}, {r.summary.totalSize / (1024 * 1024)} MB, {r.summary.totalErrors} errors -> {path}");
        if (Application.isBatchMode && r.summary.result != BuildResult.Succeeded) EditorApplication.Exit(1);
    }
}
