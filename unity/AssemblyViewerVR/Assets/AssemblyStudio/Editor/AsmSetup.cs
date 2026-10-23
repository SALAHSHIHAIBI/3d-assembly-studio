// Assembly Studio: project setup and builds, runnable from the "Assembly Studio" menu or batch mode:
//   Unity.exe -batchmode -quit -projectPath <this project> -executeMethod AsmSetup.Configure
//   Unity.exe -batchmode -quit -projectPath <this project> -executeMethod AsmSetup.BuildWindows
//   Unity.exe -batchmode -quit -projectPath <this project> -buildTarget Android -executeMethod AsmSetup.BuildQuest
// Configure is safe to re-run (e.g. after installing Android Build Support). The TextMesh Pro
// resources are committed; to re-import them in batch mode use
// -importPackage "Library/PackageCache/com.unity.ugui@*/Package Resources/TMP Essential Resources.unitypackage"
// (ImportTmp's import only completes after the method returns, so it suits the menu, not batch mode).
using System.IO;
using UnityEditor;
using UnityEditor.Build;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEditor.XR.Management;
using UnityEditor.XR.Management.Metadata;
using UnityEditor.XR.OpenXR.Features;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.XR.Management;
using UnityEngine.XR.OpenXR;
using UnityEngine.XR.OpenXR.Features.Interactions;
using UnityEngine.XR.OpenXR.Features.MetaQuestSupport;

public static class AsmSetup
{
    const string ScenePath = "Assets/Scenes/Main.unity";
    const string TmpSettings = "Assets/TextMesh Pro/Resources/TMP Settings.asset";

    [MenuItem("Assembly Studio/Set up project")]
    public static void SetUpFromMenu()
    {
        ImportTmp();
        Configure();
    }

    public static void ImportTmp()
    {
        if (File.Exists(TmpSettings)) return;
        TMPro.TMP_PackageResourceImporter.ImportResources(true, false, false);
    }

    public static void Configure()
    {
        ConfigurePlayer();
        ConfigureXR(BuildTargetGroup.Standalone);
        if (BuildPipeline.IsBuildTargetSupported(BuildTargetGroup.Android, BuildTarget.Android))
            ConfigureXR(BuildTargetGroup.Android);
        else
            Debug.LogWarning("ASM: Android Build Support isn't installed; Quest settings skipped (run Configure again after installing it)");
        CreateScene();
        AssetDatabase.SaveAssets();
        Debug.Log("ASM: project configured");
    }

    static void ConfigurePlayer()
    {
        PlayerSettings.companyName = "Assembly Studio";
        PlayerSettings.productName = "Assembly Viewer";
        PlayerSettings.colorSpace = ColorSpace.Linear;

        // Windows: a normal resizable window (desktop mode and Quest Link)
        PlayerSettings.fullScreenMode = FullScreenMode.Windowed;
        PlayerSettings.defaultScreenWidth = 1600;
        PlayerSettings.defaultScreenHeight = 900;
        PlayerSettings.resizableWindow = true;

        // Quest: 64-bit ARM, IL2CPP, Vulkan, Android 12L (API 32) as Meta requires
        var android = NamedBuildTarget.Android;
        PlayerSettings.SetApplicationIdentifier(android, "com.assemblystudio.viewer");
        PlayerSettings.SetScriptingBackend(android, ScriptingImplementation.IL2CPP);
        PlayerSettings.Android.targetArchitectures = AndroidArchitecture.ARM64;
        PlayerSettings.Android.minSdkVersion = AndroidSdkVersions.AndroidApiLevel32;
        PlayerSettings.SetUseDefaultGraphicsAPIs(BuildTarget.Android, false);
        PlayerSettings.SetGraphicsAPIs(BuildTarget.Android, new[] { GraphicsDeviceType.Vulkan });
        PlayerSettings.defaultInterfaceOrientation = UIOrientation.LandscapeLeft;

        // Headset-friendly rendering on the mobile pipeline asset: 4x MSAA, no HDR
        var mobile = AssetDatabase.LoadAssetAtPath<UniversalRenderPipelineAsset>("Assets/Settings/Mobile_RPAsset.asset");
        if (mobile)
        {
            mobile.msaaSampleCount = 4;
            mobile.supportsHDR = false;
            EditorUtility.SetDirty(mobile);
        }
    }

    static void ConfigureXR(BuildTargetGroup group)
    {
        if (!EditorBuildSettings.TryGetConfigObject(XRGeneralSettings.k_SettingsKey, out XRGeneralSettingsPerBuildTarget perTarget))
        {
            Directory.CreateDirectory("Assets/XR");
            perTarget = ScriptableObject.CreateInstance<XRGeneralSettingsPerBuildTarget>();
            AssetDatabase.CreateAsset(perTarget, "Assets/XR/XRGeneralSettingsPerBuildTarget.asset");
            EditorBuildSettings.AddConfigObject(XRGeneralSettings.k_SettingsKey, perTarget, true);
        }
        if (!perTarget.HasSettingsForBuildTarget(group)) perTarget.CreateDefaultSettingsForBuildTarget(group);
        if (!perTarget.HasManagerSettingsForBuildTarget(group)) perTarget.CreateDefaultManagerSettingsForBuildTarget(group);

        var general = perTarget.SettingsForBuildTarget(group);
        general.InitManagerOnStart = false;   // AssemblyVR starts XR itself so it can fall back to desktop mode
        XRPackageMetadataStore.AssignLoader(general.Manager, typeof(OpenXRLoader).FullName, group);
        EditorUtility.SetDirty(general);
        EditorUtility.SetDirty(perTarget);

        FeatureHelpers.RefreshFeatures(group);
        var openxr = OpenXRSettings.GetSettingsForBuildTargetGroup(group);
        if (openxr == null) throw new System.Exception($"OpenXR has no settings for {group}");
        openxr.renderMode = OpenXRSettings.RenderMode.SinglePassInstanced;
        Enable(openxr.GetFeature<OculusTouchControllerProfile>());
        Enable(openxr.GetFeature<MetaQuestTouchPlusControllerProfile>());
        if (group == BuildTargetGroup.Android) Enable(openxr.GetFeature<MetaQuestFeature>());
        EditorUtility.SetDirty(openxr);
    }

    static void Enable(UnityEngine.XR.OpenXR.Features.OpenXRFeature f)
    {
        if (f == null) return;
        f.enabled = true;
        EditorUtility.SetDirty(f);
    }

    static void CreateScene()
    {
        var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
        var cam = new GameObject("Main Camera", typeof(Camera), typeof(AudioListener)) { tag = "MainCamera" };
        cam.AddComponent<UniversalAdditionalCameraData>();
        var viewer = new GameObject("Assembly Viewer").AddComponent<AssemblyVR>();
        viewer.surface = AssetDatabase.LoadAssetAtPath<Material>("Packages/com.unity.render-pipelines.universal/Runtime/Materials/Lit.mat");
        if (viewer.surface == null) throw new System.Exception("URP Lit material not found");
        viewer.surfaceTransparent = TransparentLit(viewer.surface);
        Directory.CreateDirectory(Path.GetDirectoryName(ScenePath));
        EditorSceneManager.SaveScene(scene, ScenePath);
        EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene(ScenePath, true) };
    }

    const string TransparentPath = "Assets/AssemblyStudio/LitTransparent.mat";

    /// <summary>A copy of URP Lit set up as a transparent surface (alpha blended, no depth write).</summary>
    static Material TransparentLit(Material lit)
    {
        var m = AssetDatabase.LoadAssetAtPath<Material>(TransparentPath);
        if (m == null)
        {
            m = new Material(lit);
            AssetDatabase.CreateAsset(m, TransparentPath);
        }
        m.SetFloat("_Surface", 1);   // transparent
        m.SetFloat("_Blend", 0);     // alpha
        m.SetFloat("_SrcBlend", (float)BlendMode.SrcAlpha);
        m.SetFloat("_DstBlend", (float)BlendMode.OneMinusSrcAlpha);
        m.SetFloat("_SrcBlendAlpha", (float)BlendMode.One);
        m.SetFloat("_DstBlendAlpha", (float)BlendMode.OneMinusSrcAlpha);
        m.SetFloat("_ZWrite", 0);
        m.SetFloat("_Cull", 0);      // both sides, like the panels' glTF material
        m.SetOverrideTag("RenderType", "Transparent");
        m.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
        m.renderQueue = (int)RenderQueue.Transparent;
        m.SetColor("_BaseColor", new Color(1, 1, 1, 0.25f));
        EditorUtility.SetDirty(m);
        return m;
    }

    [MenuItem("Assembly Studio/Build for Windows")]
    public static void BuildWindows() => Build(BuildTarget.StandaloneWindows64, "Builds/Windows/AssemblyViewer.exe");

    [MenuItem("Assembly Studio/Build for Quest (APK)")]
    public static void BuildQuest() => Build(BuildTarget.Android, "Builds/Quest/AssemblyViewer.apk");

    static void Build(BuildTarget target, string path)
    {
        // Build on the target's own platform: URP strips shaders using the active platform's quality
        // settings, so building Windows while Android (Quest) is active strips the desktop renderer's
        // effects (SSAO) and the player renders black.
        if (EditorUserBuildSettings.activeBuildTarget != target)
            EditorUserBuildSettings.SwitchActiveBuildTarget(BuildPipeline.GetBuildTargetGroup(target), target);
        var report = BuildPipeline.BuildPlayer(new BuildPlayerOptions
        {
            scenes = new[] { ScenePath },
            locationPathName = path,
            target = target,
            targetGroup = BuildPipeline.GetBuildTargetGroup(target),
        });
        Debug.Log($"ASM BUILD {report.summary.result}: {path} ({report.summary.totalSize / 1048576f:0.0} MB, {report.summary.totalErrors} errors)");
        if (Application.isBatchMode && report.summary.result != BuildResult.Succeeded) EditorApplication.Exit(1);
    }
}
