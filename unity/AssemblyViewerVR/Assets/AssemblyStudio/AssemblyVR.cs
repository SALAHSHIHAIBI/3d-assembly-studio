// Assembly Studio: VR (Meta Quest, OpenXR) and desktop viewer for model.glb + steps_resolved.json.
//
// Everything is built at runtime: put this on one empty GameObject in an empty scene.
// The files come from Assets/StreamingAssets/ (`asm unity <name>` copies them there).
//
// Headset:  A / B = next / previous step, X = exploded view, Y = play / pause,
//           right stick = turn (left/right) and resize (up/down), stick click = real size,
//           grip (either hand) = grab and move the model.
// Desktop (no headset): arrows = steps, E = exploded, Space = play, R = real size,
//           right-drag = orbit, scroll = zoom.
// `-flat` on the command line: desktop mode without trying the headset.
// `-asmCapture <dir>` on the command line: desktop mode, saves step_XX.png per step and
//           exploded.png into <dir>, then quits (for Claude to check the build).
using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Threading.Tasks;
using GLTFast;
using Newtonsoft.Json.Linq;
using TMPro;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.XR;
using UnityEngine.Networking;
using UnityEngine.XR;
using UnityEngine.XR.Management;

public class AssemblyVR : MonoBehaviour
{
    public string modelFile = "model.glb";
    public string stepsFile = "steps_resolved.json";
    public float moveSeconds = 1.0f;
    public float playInterval = 2.2f;
    public float displaySize = 0.4f;          // small models are scaled up so the largest side is this (m)
    public Color highlight = new Color(1f, 0.42f, 0f);
    // URP Lit, set by AsmSetup. Everything (model included) uses it, so it's the one shader the build needs.
    public Material surface;
    // URP Lit set to transparent (also an asset, so its shader variant is in the build): see-through
    // parts such as polycarbonate guards.
    public Material surfaceTransparent;

    // glTFast's own shader graphs need every variant listed for builds; CAD exports only carry
    // colour, metalness and roughness, so map them onto URP Lit instead.
    class CadMaterials : GLTFast.Materials.IMaterialGenerator
    {
        readonly Material template, transparent;
        public CadMaterials(Material template, Material transparent) { this.template = template; this.transparent = transparent; }
        public Material GetDefaultMaterial(bool pointsSupport = false) => new Material(template);
        public void SetLogger(GLTFast.Logging.ICodeLogger logger) { }

        public Material GenerateMaterial(GLTFast.Schema.MaterialBase gltfMaterial, IGltfReadable gltf, bool pointsSupport = false)
        {
            var pbr = gltfMaterial.PbrMetallicRoughness;
            var seeThrough = pbr != null && pbr.BaseColor.a < 0.99f && transparent != null;
            var m = new Material(seeThrough ? transparent : template) { name = gltfMaterial.name };
            if (pbr != null)
            {
                m.SetColor("_BaseColor", pbr.BaseColor);
                m.SetFloat("_Metallic", pbr.metallicFactor);
                m.SetFloat("_Smoothness", 1f - pbr.roughnessFactor);
            }
            return m;
        }
    }

    // Room layout (metres, floor = 0, user starts at the origin facing +Z)
    static readonly Vector3 TableCentre = new Vector3(0f, 0f, 0.65f);
    const float TableHeight = 0.78f;

    class Step
    {
        public string title, text, note;
        public List<string> parts = new();
        public List<string> tools = new();
        public Vector2? camera;               // azimuth, elevation (degrees, CAD convention)
    }

    readonly List<Step> steps = new();
    readonly Dictionary<string, Transform> parts = new();
    readonly Dictionary<string, Vector3> rest = new();
    readonly Dictionary<string, Vector3> offset = new();
    readonly Dictionary<string, int> stepOf = new();
    string title = "Assembly";
    Vector2 defaultCamera = new Vector2(35, 28);

    Transform pivot, flip, model, rig, head, leftHand, rightHand, panel;
    Camera cam;
    TextMeshPro header, body, footer;
    float fitScale = 1f;
    int current;
    bool exploded, vr, realSize;
    Coroutine playing, moving;
    string error;

    // Flat-mode orbit camera
    float orbitAz, orbitEl;

    InputAction next, prev, explode, play, stick, stickClick, gripL, gripR, look, zoom, orbit, realSizeKey;
    Transform grabbedBy;
    Vector3 grabPos;
    Quaternion grabRot;

    IEnumerator Start()
    {
        var capture = CaptureDir();
        BuildRoom();
        BuildPanel();
        SetupInput();

        if (capture == null && Array.IndexOf(Environment.GetCommandLineArgs(), "-flat") < 0) yield return StartXR();
        SetupCamera();
        SetPanel("Loading…", "", "");

        string json = null;
        yield return Fetch(stepsFile, r => json = r.downloadHandler.text);
        byte[] glb = null;
        yield return Fetch(modelFile, r => glb = r.downloadHandler.data);
        if (error != null) { SetPanel("Couldn't load the assembly", error, ""); yield break; }

        LoadSteps(json);
        var load = LoadModel(glb);
        yield return new WaitUntil(() => load.IsCompleted);
        if (error != null) { SetPanel("Couldn't load the model", error, ""); yield break; }

        PlaceOnTable();
        Show(0, false);
        if (capture != null) yield return Capture(capture);
    }

    // ---------- loading ----------

    static string CaptureDir()
    {
        var args = Environment.GetCommandLineArgs();
        for (int i = 0; i < args.Length - 1; i++)
            if (args[i] == "-asmCapture") return args[i + 1];
        return null;
    }

    IEnumerator Fetch(string file, Action<UnityWebRequest> done)
    {
        // StreamingAssets is inside the APK on Android, so read it through UnityWebRequest everywhere.
        var path = Path.Combine(Application.streamingAssetsPath, file);
        if (!path.Contains("://")) path = new Uri(path).AbsoluteUri;
        using var r = UnityWebRequest.Get(path);
        yield return r.SendWebRequest();
        if (r.result != UnityWebRequest.Result.Success) error = $"{file}: {r.error}. Run `asm unity <project>` first.";
        else done(r);
    }

    // CAD frame (mm, Z up, right-handed) -> Unity (m, Y up, left-handed; glTFast flips X).
    static Vector3 CadToUnity(JToken v) =>
        new Vector3(-(float)v[0], (float)v[2], -(float)v[1]) / 1000f;

    static Vector2 ReadCamera(JToken c) =>
        new Vector2((float)c["azimuth"], (float)c["elevation"]);

    void LoadSteps(string json)
    {
        var data = JObject.Parse(json);
        title = (string)data["title"] ?? title;
        if (data["camera"] is JObject c) defaultCamera = ReadCamera(c);
        foreach (var s in data["steps"])
        {
            var step = new Step { title = (string)s["title"], text = (string)s["text"], note = (string)s["note"] };
            if (s["camera"] is JObject sc) step.camera = ReadCamera(sc);
            if (s["tools"] is JArray tools) foreach (var t in tools) step.tools.Add((string)t);
            foreach (var p in s["parts"])
            {
                var id = (string)p;
                step.parts.Add(id);
                stepOf[id] = steps.Count;
                offset[id] = CadToUnity(s["moves"][id]["offset_mm"]);
            }
            steps.Add(step);
        }
    }

    async Task LoadModel(byte[] glb)
    {
        // pivot (user moves/turns/scales it) > flip (turns the model over for underside steps) > model
        flip = new GameObject("Flip").transform;
        flip.SetParent(pivot, false);
        model = new GameObject("Model").transform;
        model.SetParent(flip, false);
        var gltf = new GltfImport(materialGenerator: new CadMaterials(surface, surfaceTransparent));
        if (!await gltf.LoadGltfBinary(glb)) { error = "model.glb could not be read"; return; }
        await gltf.InstantiateMainSceneAsync(model);
        foreach (var t in model.GetComponentsInChildren<Transform>())
            if (stepOf.ContainsKey(t.name) && !parts.ContainsKey(t.name))
            {
                parts[t.name] = t;
                rest[t.name] = t.localPosition;
            }
    }

    // ---------- scene ----------

    void BuildRoom()
    {
        RenderSettings.ambientMode = UnityEngine.Rendering.AmbientMode.Trilight;
        RenderSettings.ambientSkyColor = new Color(0.75f, 0.77f, 0.8f);
        RenderSettings.ambientEquatorColor = new Color(0.5f, 0.5f, 0.52f);
        RenderSettings.ambientGroundColor = new Color(0.3f, 0.3f, 0.3f);

        var sun = new GameObject("Light").AddComponent<Light>();
        sun.type = LightType.Directional;
        sun.intensity = 1.1f;
        sun.shadows = LightShadows.Soft;
        sun.transform.rotation = Quaternion.Euler(50, -30, 0);

        var fill = new GameObject("Fill").AddComponent<Light>();
        fill.type = LightType.Directional;
        fill.intensity = 0.35f;
        fill.transform.rotation = Quaternion.Euler(20, 150, 0);

        Box("Floor", new Vector3(0, -0.01f, 0), new Vector3(8, 0.02f, 8), new Color(0.22f, 0.23f, 0.25f));
        table.Add(Box("Table top", TableCentre + Vector3.up * (TableHeight - 0.02f), new Vector3(1.0f, 0.04f, 0.7f), new Color(0.62f, 0.5f, 0.38f)));
        foreach (var x in new[] { -0.45f, 0.45f })
            foreach (var z in new[] { -0.3f, 0.3f })
                table.Add(Box("Table leg", TableCentre + new Vector3(x, (TableHeight - 0.04f) / 2, z), new Vector3(0.05f, TableHeight - 0.04f, 0.05f), new Color(0.3f, 0.3f, 0.32f)));

        pivot = new GameObject("Assembly").transform;
        pivot.position = TableCentre + Vector3.up * TableHeight;
    }

    GameObject Box(string name, Vector3 pos, Vector3 size, Color color, Transform parent = null)
    {
        var g = GameObject.CreatePrimitive(PrimitiveType.Cube);
        g.name = name;
        Destroy(g.GetComponent<Collider>());
        if (parent) g.transform.SetParent(parent, false);
        g.transform.localPosition = pos;
        g.transform.localScale = size;
        var r = g.GetComponent<Renderer>();
        if (surface) r.sharedMaterial = surface;
        Tint(r, color);
        return g;
    }

    static void Tint(Renderer r, Color c)
    {
        var block = new MaterialPropertyBlock();
        block.SetColor("_BaseColor", c);
        r.SetPropertyBlock(block);
    }

    void BuildPanel()
    {
        panel = new GameObject("Panel").transform;
        Box("Background", new Vector3(0, 0, 0.006f), new Vector3(0.62f, 0.42f, 0.01f), new Color(0.1f, 0.11f, 0.13f), panel);

        // Rects are centred on their position; text starts at the top-left of each rect.
        header = Text("Header", new Vector3(0, 0.155f, 0), new Vector2(0.58f, 0.08f), 0.26f, FontStyles.Bold, new Color(1f, 0.6f, 0.25f));
        body = Text("Body", new Vector3(0, 0.0f, 0), new Vector2(0.58f, 0.2f), 0.22f, FontStyles.Normal, Color.white);
        footer = Text("Footer", new Vector3(0, -0.165f, 0), new Vector2(0.58f, 0.06f), 0.15f, FontStyles.Normal, new Color(0.7f, 0.72f, 0.76f));
    }

    TextMeshPro Text(string name, Vector3 pos, Vector2 rect, float size, FontStyles style, Color color)
    {
        var t = new GameObject(name).AddComponent<TextMeshPro>();
        t.transform.SetParent(panel, false);
        t.transform.localPosition = pos;
        t.rectTransform.sizeDelta = rect;
        t.fontSize = size;
        t.fontStyle = style;
        t.color = color;
        t.alignment = TextAlignmentOptions.TopLeft;
        t.textWrappingMode = TextWrappingModes.Normal;
        t.overflowMode = TextOverflowModes.Ellipsis;
        return t;
    }

    void SetPanel(string h, string b, string f)
    {
        header.text = h;
        body.text = b;
        footer.text = f;
    }

    // ---------- XR / camera ----------

    IEnumerator StartXR()
    {
        var manager = XRGeneralSettings.Instance ? XRGeneralSettings.Instance.Manager : null;
        if (manager == null) yield break;
        yield return manager.InitializeLoader();
        if (manager.activeLoader == null) { Debug.Log("No headset: desktop mode"); yield break; }
        manager.StartSubsystems();
        vr = true;
        var inputs = new List<XRInputSubsystem>();
        SubsystemManager.GetSubsystems(inputs);
        foreach (var s in inputs) s.TrySetTrackingOriginMode(TrackingOriginModeFlags.Floor);
    }

    void OnDestroy()
    {
        var manager = XRGeneralSettings.Instance ? XRGeneralSettings.Instance.Manager : null;
        if (vr && manager != null && manager.isInitializationComplete)
        {
            manager.StopSubsystems();
            manager.DeinitializeLoader();
        }
    }

    void SetupCamera()
    {
        rig = new GameObject("Rig").transform;
        cam = Camera.main;
        if (cam == null) cam = new GameObject("Main Camera") { tag = "MainCamera" }.AddComponent<Camera>();
        head = cam.transform;
        head.SetParent(rig, false);
        cam.clearFlags = CameraClearFlags.SolidColor;
        cam.backgroundColor = new Color(0.16f, 0.17f, 0.19f);
        cam.nearClipPlane = 0.02f;
        if (!head.GetComponent<AudioListener>()) head.gameObject.AddComponent<AudioListener>();

        if (vr)
        {
            var tpd = head.gameObject.AddComponent<TrackedPoseDriver>();
            tpd.positionInput = new InputActionProperty(new InputAction(binding: "<XRHMD>/centerEyePosition"));
            tpd.rotationInput = new InputActionProperty(new InputAction(binding: "<XRHMD>/centerEyeRotation"));
            tpd.positionInput.action.Enable();
            tpd.rotationInput.action.Enable();
            leftHand = Controller("Left hand", "LeftHand");
            rightHand = Controller("Right hand", "RightHand");

            // Panel floats to the left of the table, turned towards the user.
            panel.position = TableCentre + new Vector3(-0.72f, 1.32f, -0.05f);
            panel.rotation = Quaternion.LookRotation(panel.position - new Vector3(0, 1.5f, -0.2f));
        }
        else
        {
            cam.fieldOfView = 40;
            panel.SetParent(head, false);
            // Top-left corner of the window (40° vertical FOV, 1 m away)
            panel.localPosition = new Vector3(-0.38f, 0.19f, 1.0f);
            panel.localRotation = Quaternion.identity;
            panel.localScale = Vector3.one * 0.7f;
        }
    }

    Transform Controller(string name, string hand)
    {
        var t = new GameObject(name).transform;
        t.SetParent(rig, false);
        var tpd = t.gameObject.AddComponent<TrackedPoseDriver>();
        tpd.positionInput = new InputActionProperty(new InputAction(binding: $"<XRController>{{{hand}}}/devicePosition"));
        tpd.rotationInput = new InputActionProperty(new InputAction(binding: $"<XRController>{{{hand}}}/deviceRotation"));
        tpd.positionInput.action.Enable();
        tpd.rotationInput.action.Enable();
        Box("Controller", new Vector3(0, -0.01f, -0.03f), new Vector3(0.03f, 0.03f, 0.1f), new Color(0.85f, 0.85f, 0.88f), t);
        return t;
    }

    // ---------- placing and steps ----------

    Bounds ModelBounds()
    {
        var rs = model.GetComponentsInChildren<Renderer>(true);
        var b = rs.Length > 0 ? rs[0].bounds : new Bounds(model.position, Vector3.zero);
        foreach (var r in rs) b.Encapsulate(r.bounds);
        return b;
    }

    readonly List<GameObject> table = new();
    const float FloorStanding = 0.9f;   // models bigger than this (m) are machines: they stand on the floor

    void PlaceOnTable()
    {
        // Centre the assembled model on the pivot with its base on the table (or on the floor for a
        // machine-sized model, which also stands further away).
        foreach (var kv in parts) kv.Value.gameObject.SetActive(true);
        var b = ModelBounds();
        if (Mathf.Max(b.size.x, b.size.y, b.size.z) > FloorStanding)
        {
            foreach (var g in table) g.SetActive(false);
            pivot.position = new Vector3(0, 0, 1.6f);
            if (vr)
            {
                panel.position = new Vector3(-1.3f, 1.45f, 1.2f);
                panel.rotation = Quaternion.LookRotation(panel.position - new Vector3(0, 1.5f, -0.2f));
            }
            b = ModelBounds();   // the model moved with the pivot
        }
        model.position += pivot.position - new Vector3(b.center.x, b.min.y, b.center.z);
        // Turning over happens about the model's mid-height, so it still rests on the table.
        flip.localPosition = Vector3.up * b.size.y / 2;
        model.localPosition -= Vector3.up * b.size.y / 2;
        modelRest = model.localPosition;
        var largest = Mathf.Max(b.size.x, b.size.y, b.size.z);
        fitScale = largest > 0 && largest < displaySize ? displaySize / largest : 1f;
        pivot.localScale = Vector3.one * fitScale;
        // Turn the model so the user (looking along +Z) sees it from the default render angle.
        pivot.rotation = Quaternion.Euler(0, 180 + defaultCamera.x, 0);

        // Exploded view: each part travels its own insertion path, later steps further out, so the
        // parts fan out in assembly order instead of overlapping. Lift it so nothing sinks into the table.
        // The fan-out per step shrinks for long plans, so 40 steps don't scatter parts metres away.
        float gap = b.size.y * 0.12f * Mathf.Min(1f, 6f / Mathf.Max(1, steps.Count)), lowest = 0;
        foreach (var id in parts.Keys)
        {
            var o = offset[id];
            var dir = o.sqrMagnitude > 1e-10f ? o.normalized : Vector3.up;
            explodedOffset[id] = o + dir * gap * stepOf[id];
            lowest = Mathf.Min(lowest, explodedOffset[id].y);
        }
        explodeLift = -lowest;
    }

    readonly Dictionary<string, Vector3> explodedOffset = new();
    Vector3 modelRest;
    float explodeLift;

    void Show(int index, bool animate)
    {
        if (steps.Count == 0) return;
        current = Mathf.Clamp(index, 0, steps.Count - 1);
        if (moving != null) { StopCoroutine(moving); moving = null; }
        foreach (var kv in parts)
        {
            var k = stepOf[kv.Key];
            kv.Value.gameObject.SetActive(exploded || k <= current);
            kv.Value.localPosition = rest[kv.Key] + (exploded ? explodedOffset[kv.Key] : Vector3.zero);
            foreach (var r in kv.Value.GetComponentsInChildren<Renderer>()) r.SetPropertyBlock(null);
        }
        model.localPosition = modelRest + (exploded ? Vector3.up * explodeLift : Vector3.zero);
        var s = steps[current];
        // Steps whose camera looks from below happen on the underside: show the model turned over,
        // as you'd do on a bench.
        var turned = !exploded && (s.camera ?? defaultCamera).y < 0;
        flip.localRotation = turned ? Quaternion.Euler(180, 0, 0) : Quaternion.identity;
        if (animate && !exploded) moving = StartCoroutine(MoveIn(s));

        var tools = s.tools.Count > 0 ? $"\n<color=#9fb4cc>Tools: {string.Join(", ", s.tools)}</color>" : "";
        if (turned) tools += "\n<color=#9fb4cc>Shown turned over so you can see the underside.</color>";
        var note = string.IsNullOrEmpty(s.note) ? "" : $"\n<color=#ffb36b>Note: {s.note}</color>";
        var size = realSize ? "real size" : $"{pivot.localScale.x:0.#}× real size";
        var keys = vr ? "A next · B back · X explode · Y play · grip to move" : "← → steps · E explode · Space play · R real size";
        SetPanel($"Step {current + 1} of {steps.Count} · {s.title}", $"{s.text}{tools}{note}",
                 $"{title} · {(exploded ? "exploded view · " : "")}{size}\n{keys}");
        if (!vr) AimOrbit(s.camera ?? defaultCamera);
    }

    void SetHighlight(Step step, Color c)
    {
        var block = new MaterialPropertyBlock();
        block.SetColor("_BaseColor", c);
        block.SetColor("baseColorFactor", c);   // glTFast shader graphs
        foreach (var id in step.parts)
            if (parts.TryGetValue(id, out var t))
                foreach (var r in t.GetComponentsInChildren<Renderer>()) r.SetPropertyBlock(block);
    }

    void ClearHighlight(Step step)
    {
        foreach (var id in step.parts)
            if (parts.TryGetValue(id, out var t))
                foreach (var r in t.GetComponentsInChildren<Renderer>()) r.SetPropertyBlock(null);
    }

    IEnumerator MoveIn(Step step)
    {
        for (float t = 0; t < 1f; t += Time.deltaTime / moveSeconds)
        {
            var e = t * t * (3f - 2f * t);
            foreach (var id in step.parts)
                if (parts.TryGetValue(id, out var p)) p.localPosition = rest[id] + offset[id] * (1f - e);
            SetHighlight(step, highlight);
            yield return null;
        }
        foreach (var id in step.parts)
            if (parts.TryGetValue(id, out var p)) p.localPosition = rest[id];
        // Keep the new parts orange for a moment so it's clear what just went in.
        yield return new WaitForSeconds(0.8f);
        ClearHighlight(step);
        moving = null;
    }

    IEnumerator Play()
    {
        exploded = false;
        Show(0, true);
        while (current < steps.Count - 1)
        {
            yield return new WaitForSeconds(playInterval);
            Show(current + 1, true);
        }
        playing = null;
    }

    void TogglePlay()
    {
        if (playing != null) { StopCoroutine(playing); playing = null; }
        else playing = StartCoroutine(Play());
    }

    void ToggleRealSize()
    {
        realSize = !realSize;
        pivot.localScale = Vector3.one * (realSize ? 1f : fitScale);
        Show(current, false);
    }

    // ---------- input ----------

    InputAction Action(string name, params string[] bindings)
    {
        var a = new InputAction(name, InputActionType.Button);
        foreach (var b in bindings) a.AddBinding(b);
        a.Enable();
        return a;
    }

    void SetupInput()
    {
        next = Action("next", "<XRController>{RightHand}/primaryButton", "<Keyboard>/rightArrow", "<Keyboard>/pageDown");
        prev = Action("prev", "<XRController>{RightHand}/secondaryButton", "<Keyboard>/leftArrow", "<Keyboard>/pageUp");
        explode = Action("explode", "<XRController>{LeftHand}/primaryButton", "<Keyboard>/e");
        play = Action("play", "<XRController>{LeftHand}/secondaryButton", "<Keyboard>/space");
        stickClick = Action("realSize", "<XRController>{RightHand}/thumbstickClicked");
        realSizeKey = Action("realSizeKey", "<Keyboard>/r");
        gripL = Action("gripL", "<XRController>{LeftHand}/gripPressed");
        gripR = Action("gripR", "<XRController>{RightHand}/gripPressed");
        stick = new InputAction("stick", InputActionType.Value, "<XRController>{RightHand}/thumbstick");
        stick.Enable();
        look = new InputAction("look", InputActionType.Value, "<Mouse>/delta");
        look.Enable();
        zoom = new InputAction("zoom", InputActionType.Value, "<Mouse>/scroll/y");
        zoom.Enable();
        orbit = Action("orbit", "<Mouse>/rightButton");
    }

    void Update()
    {
        if (steps.Count == 0 || pivot == null) return;
        if (next.WasPressedThisFrame()) Show(current + 1, true);
        if (prev.WasPressedThisFrame()) Show(current - 1, false);
        if (explode.WasPressedThisFrame()) { exploded = !exploded; Show(current, false); }
        if (play.WasPressedThisFrame()) TogglePlay();
        if (stickClick.WasPressedThisFrame() || realSizeKey.WasPressedThisFrame()) ToggleRealSize();

        if (vr) UpdateHands();
        else UpdateOrbit();
    }

    void UpdateHands()
    {
        var s = stick.ReadValue<Vector2>();
        if (grabbedBy == null && s.sqrMagnitude > 0.04f)
        {
            pivot.Rotate(0, -s.x * 90f * Time.deltaTime, 0, Space.World);
            if (Mathf.Abs(s.y) > 0.3f)
            {
                realSize = false;
                var k = Mathf.Clamp(pivot.localScale.x * (1f + s.y * Time.deltaTime), 0.2f, 20f);
                pivot.localScale = Vector3.one * k;
            }
        }

        // Grip grabs the whole model; it follows the hand until released.
        var hand = gripR.IsPressed() ? rightHand : gripL.IsPressed() ? leftHand : null;
        if (hand != grabbedBy)
        {
            grabbedBy = hand;
            if (hand != null)
            {
                var inv = Quaternion.Inverse(hand.rotation);
                grabPos = inv * (pivot.position - hand.position);
                grabRot = inv * pivot.rotation;
            }
        }
        if (grabbedBy != null)
        {
            pivot.position = grabbedBy.position + grabbedBy.rotation * grabPos;
            pivot.rotation = grabbedBy.rotation * grabRot;
        }
    }

    void AimOrbit(Vector2 azEl)
    {
        orbitAz = azEl.x;
        orbitEl = azEl.y;
        // Frame whatever is showing (the exploded view is much taller than the assembly).
        var b = new Bounds();
        bool any = false;
        foreach (var r in model.GetComponentsInChildren<Renderer>())
        {
            if (any) b.Encapsulate(r.bounds); else b = r.bounds;
            any = true;
        }
        if (!any) return;
        focus = pivot.InverseTransformPoint(b.center);
        focusSize = b.size.magnitude / pivot.localScale.x;
        PlaceOrbitCamera();
    }

    void UpdateOrbit()
    {
        if (orbit.IsPressed())
        {
            var d = look.ReadValue<Vector2>();
            orbitAz -= d.x * 0.25f;
            orbitEl = Mathf.Clamp(orbitEl - d.y * 0.25f, -85f, 85f);
        }
        var z = zoom.ReadValue<float>();
        if (Mathf.Abs(z) > 0.01f) orbitZoom = Mathf.Clamp(orbitZoom * Mathf.Pow(0.9f, Mathf.Sign(z)), 0.2f, 5f);
        PlaceOrbitCamera();
    }

    Vector3 focus;          // pivot-local centre of what's showing
    float focusSize;        // its diagonal at scale 1 (m)
    float orbitZoom = 1f;   // scroll wheel

    void PlaceOrbitCamera()
    {
        if (head == null || model == null) return;
        // Same angles as the rendered step images: azimuth/elevation in the model's own CAD frame.
        float az = orbitAz * Mathf.Deg2Rad, el = orbitEl * Mathf.Deg2Rad;
        var toCamCad = new Vector3(-Mathf.Sin(az) * Mathf.Cos(el), Mathf.Sin(el), Mathf.Cos(az) * Mathf.Cos(el));
        var toCam = pivot.rotation * flip.localRotation * toCamCad;
        var centre = pivot.TransformPoint(focus);
        // Distance that fits the diagonal in a 40° view, leaving room for the panel on the left.
        var dist = focusSize * pivot.localScale.x * 1.9f * orbitZoom;
        head.position = centre + toCam * dist;
        head.rotation = Quaternion.LookRotation(centre - head.position, Vector3.up);
    }

    // ---------- self-check screenshots ----------

    IEnumerator Capture(string dir)
    {
        Directory.CreateDirectory(dir);
        for (int i = 0; i < steps.Count; i++)
        {
            exploded = false;
            Show(i, false);
            SetHighlight(steps[i], highlight);
            yield return new WaitForSeconds(0.3f);
            yield return new WaitForEndOfFrame();
            ScreenCapture.CaptureScreenshot(Path.Combine(dir, $"step_{i + 1:00}.png"));
            yield return null;
        }
        exploded = true;
        Show(steps.Count - 1, false);
        yield return new WaitForSeconds(0.3f);
        yield return new WaitForEndOfFrame();
        ScreenCapture.CaptureScreenshot(Path.Combine(dir, "exploded.png"));
        yield return new WaitForSeconds(0.5f);
        Application.Quit();
    }
}
