using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Runtime.CompilerServices;
using System.Security.Cryptography;
using System.Text;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.SceneManagement;
using UnityEngine.UI;

namespace Doorstop
{
    // Pure mscorlib entrypoint — zero UnityEngine or Assembly-CSharp references here.
    public static class Entrypoint
    {
        public static void Start()
        {
            SffZhMod.Bootstrap.Init();
        }
    }
}

namespace SffZhMod
{
    // Pure mscorlib/System bootstrapper: safe to execute inside mono_jit_init_version
    // BEFORE Unity loads UnityEngine.CoreModule or registers native internal calls.
    public static class Bootstrap
    {
        private static bool _initialized;
        private static bool _sceneHooked;
        public static string ModDir;

        public static void Init()
        {
            if (_initialized) return;
            _initialized = true;

            try
            {
                string asmPath = typeof(Bootstrap).Assembly.Location;
                ModDir = Path.GetDirectoryName(asmPath);
                ModLog.Init(Path.Combine(ModDir, "mod.log"));
                ModLog.Info("=== Soup for Four zh-CN Mod Booting (Doorstop) ===");
                ModLog.Info("Assembly: " + asmPath);
                ModLog.Info("ModDir: " + ModDir);

                if (IsAssemblyLoaded("Assembly-CSharp"))
                {
                    HookUnityOnce();
                    return;
                }

                AppDomain.CurrentDomain.AssemblyLoad += OnAssemblyLoad;
                ModLog.Info("Deferred Unity hook: waiting for Assembly-CSharp to load.");
            }
            catch (Exception ex)
            {
                try { ModLog.Error("Bootstrap.Init exception: " + ex); } catch { }
            }
        }

        private static bool IsAssemblyLoaded(string targetName)
        {
            Assembly[] loaded = AppDomain.CurrentDomain.GetAssemblies();
            for (int i = 0; i < loaded.Length; i++)
            {
                try
                {
                    string n = loaded[i].GetName().Name;
                    if (string.Equals(n, targetName, StringComparison.OrdinalIgnoreCase))
                        return true;
                }
                catch { }
            }
            return false;
        }

        private static void OnAssemblyLoad(object sender, AssemblyLoadEventArgs args)
        {
            if (_sceneHooked || args == null || args.LoadedAssembly == null) return;
            try
            {
                string name = args.LoadedAssembly.GetName().Name;
                if (string.Equals(name, "Assembly-CSharp", StringComparison.OrdinalIgnoreCase))
                {
                    AppDomain.CurrentDomain.AssemblyLoad -= OnAssemblyLoad;
                    HookUnityOnce();
                }
            }
            catch (Exception ex)
            {
                ModLog.Error("OnAssemblyLoad exception: " + ex);
            }
        }

        [MethodImpl(MethodImplOptions.NoInlining)]
        private static void HookUnityOnce()
        {
            if (_sceneHooked) return;
            _sceneHooked = true;
            UnityBridge.HookSceneLoaded();
        }
    }

    // Isolated UnityEngine bridge: JIT-compiled only after Assembly-CSharp (and all Unity icalls) are loaded.
    internal static class UnityBridge
    {
        private static SffZhController _controller;
        private static bool _envLogged;

        [MethodImpl(MethodImplOptions.NoInlining)]
        public static void HookSceneLoaded()
        {
            try
            {
                SceneManager.sceneLoaded += OnSceneLoaded;
                ModLog.Info("Subscribed to SceneManager.sceneLoaded after Assembly-CSharp load.");
            }
            catch (Exception ex)
            {
                ModLog.Error("UnityBridge.HookSceneLoaded exception: " + ex);
            }
        }

        private static void OnSceneLoaded(Scene scene, LoadSceneMode mode)
        {
            try
            {
                if (!_envLogged)
                {
                    _envLogged = true;
                    try
                    {
                        ModLog.Info("Unity: " + Application.unityVersion + " | OS: " + SystemInfo.operatingSystem);
                    }
                    catch (Exception envEx)
                    {
                        ModLog.Warn("Could not query Unity/OS env info: " + envEx.Message);
                    }
                }

                ModLog.Info("Scene loaded: '" + scene.name + "' (buildIndex=" + scene.buildIndex + ", mode=" + mode + ")");
                if (_controller == null)
                {
                    GameObject go = new GameObject("SffZhModController");
                    go.hideFlags = HideFlags.HideAndDontSave;
                    UnityEngine.Object.DontDestroyOnLoad(go);
                    _controller = go.AddComponent<SffZhController>();
                }
                else
                {
                    _controller.OnSceneReady();
                }
            }
            catch (Exception ex)
            {
                ModLog.Error("UnityBridge.OnSceneLoaded exception: " + ex);
            }
        }
    }

    internal static class ModLog
    {
        private static string _logPath;
        private static readonly object _lock = new object();
        private static readonly Encoding Utf8NoBom = new UTF8Encoding(false);

        public static void Init(string path)
        {
            _logPath = path;
            try
            {
                lock (_lock)
                {
                    File.WriteAllText(_logPath, string.Empty, Utf8NoBom);
                }
            }
            catch { }
        }

        public static void Info(string msg)
        {
            Write("INFO", msg);
        }

        public static void Warn(string msg)
        {
            Write("WARN", msg);
        }

        public static void Error(string msg)
        {
            Write("ERROR", msg);
        }

        private static void Write(string level, string msg)
        {
            string line = string.Format("[{0}] [{1}] {2}", DateTime.Now.ToString("HH:mm:ss.fff"), level, msg);
            try
            {
                if (!string.IsNullOrEmpty(_logPath))
                {
                    lock (_lock)
                    {
                        File.AppendAllText(_logPath, line + Environment.NewLine, Utf8NoBom);
                    }
                }
            }
            catch { }
        }
    }

    internal class ModConfig
    {
        public string modVersion = "1.0.0";
        public bool firstRunApplied = false;
        public int modLang = 0; // 0 = zh-CN, 1 = en, 2 = ru
        public float cjkCpsScale = 0.62f;
        public bool enableHotReload = true;
        public bool useCustomLogo = true;
        public string[] preferredBodyFonts = DefaultBodyFonts();
        public string[] preferredBoldFonts = DefaultBoldFonts();

        public static string[] DefaultBodyFonts()
        {
            return new string[]
            {
                "Fusion Pixel 12px Proportional zh_hans",
                "Fusion Pixel 12px Monospaced zh_hans",
                "Ark Pixel 12px Proportional zh_cn",
                "Ark Pixel 12px Proportional zh_hans",
                "Zpix",
                "SimSun",
                "NSimSun",
                "Microsoft YaHei",
                "DengXian",
                "SimHei",
                "MS Gothic",
                "Yu Gothic",
                "Malgun Gothic",
                "WenQuanYi Bitmap Song",
                "Noto Sans CJK SC",
                "Noto Serif CJK SC"
            };
        }

        public static string[] DefaultBoldFonts()
        {
            return new string[]
            {
                "Fusion Pixel 12px Proportional zh_hans",
                "Ark Pixel 12px Proportional zh_cn",
                "Ark Pixel 12px Proportional zh_hans",
                "Zpix",
                "SimSun",
                "NSimSun",
                "Microsoft YaHei Bold",
                "Microsoft YaHei",
                "SimHei",
                "DengXian",
                "MS Gothic",
                "Yu Gothic",
                "Malgun Gothic",
                "WenQuanYi Bitmap Song",
                "Noto Sans CJK SC"
            };
        }
    }

    internal class OrigLine
    {
        public string Ru;
        public string En;
        public string RuHash;
    }

    internal class UiTransEntry
    {
        public string Zh;
        public string RuHash;
    }

    internal class DlgTransEntry
    {
        public int Index;
        public string Zh;
        public string RuHash;
    }

    public class SffZhController : MonoBehaviour
    {
        private static readonly Encoding Utf8NoBom = new UTF8Encoding(false);

        private ModConfig _cfg = new ModConfig();
        private string _configPath;
        private string _missingLogPath;

        // Reflected fields on Story, Ui, Blip
        private FieldInfo _fiStoryD;
        private FieldInfo _fiStoryUi;
        private FieldInfo _fiUiFont;
        private FieldInfo _fiUiBold;
        private FieldInfo _fiUiSpr;
        private FieldInfo _fiBlipV;
        private FieldInfo _fiVoiceCps;

        // Pristine originals (captured once per Story.Load instance)
        private Dictionary<string, Story.Line> _boundStoryUi;
        private Dictionary<string, List<Story.Line>> _boundStoryD;
        private readonly Dictionary<string, OrigLine> _origUi = new Dictionary<string, OrigLine>();
        private readonly Dictionary<string, List<OrigLine>> _origD = new Dictionary<string, List<OrigLine>>();

        // Resolved zh-CN mappings for active Story instance
        private readonly Dictionary<string, string> _zhUi = new Dictionary<string, string>();
        private readonly Dictionary<string, List<string>> _zhD = new Dictionary<string, List<string>>();
        private readonly HashSet<string> _missingKeys = new HashSet<string>();

        // Loaded external translation dictionaries
        private readonly Dictionary<string, UiTransEntry> _fileUi = new Dictionary<string, UiTransEntry>();
        private readonly Dictionary<string, List<DlgTransEntry>> _fileDlg = new Dictionary<string, List<DlgTransEntry>>();
        private readonly Dictionary<string, string> _globalDlgByHash = new Dictionary<string, string>();
        private readonly Dictionary<string, string> _overrideUi = new Dictionary<string, string>();
        private readonly Dictionary<string, string> _overrideDlg = new Dictionary<string, string>();

        // Font state
        private Font _origFont;
        private Font _origBold;
        private string[] _origBodyNames;
        private string[] _origBoldNames;
        private Font _tier2Body;
        private Font _tier2Bold;
        private bool _fontsCaptured;
        private bool _usingTier2;
        private bool _cjkFontsActive;

        // Logo state
        private Sprite _origLogoRu;
        private Sprite _origLogoEn;
        private Sprite _customLogoZh;
        private Texture2D _customLogoTex;
        private bool _logosCaptured;

        // Blip CPS state
        private readonly Dictionary<char, float> _origBlipCps = new Dictionary<char, float>();
        private bool _blipCaptured;
        private bool _blipScaled;

        // Language state machine
        private bool _setupDone;
        private int _modLang; // 0 = zh-CN, 1 = en, 2 = ru
        private int _lastUnitySlot = -1;
        private int _appliedStoryForce = -1;

        private void Awake()
        {
            _configPath = Path.Combine(Bootstrap.ModDir, "config.json");
            _missingLogPath = Path.Combine(Bootstrap.ModDir, "missing_keys.log");

            Font.textureRebuilt += OnFontTextureRebuilt;
            BindReflection();
            LoadConfig(true);
            TryFullSetup("Awake");
        }

        private void OnDestroy()
        {
            Font.textureRebuilt -= OnFontTextureRebuilt;
        }

        public void OnSceneReady()
        {
            TryFullSetup("OnSceneReady");
        }

        private void Start()
        {
            if (!_setupDone)
            {
                TryFullSetup("Start");
            }
            if (_setupDone)
            {
                CheckStoryForceOverride("Start");
            }
        }

        private void LateUpdate()
        {
            try
            {
                if (!_setupDone)
                {
                    TryFullSetup("LateUpdate");
                    if (!_setupDone) return;
                }

                // Detect if Story.Reload() wiped Story.ui / Story.d
                Dictionary<string, Story.Line> curUi = GetStoryUi(false);
                Dictionary<string, List<Story.Line>> curD = GetStoryD(false);
                if (curUi == null || curD == null)
                {
                    Story.HasUi("m_lang");
                    curUi = GetStoryUi(false);
                    curD = GetStoryD(false);
                }
                if (curUi != null && curD != null && (curUi != _boundStoryUi || curD != _boundStoryD))
                {
                    ModLog.Info("Detected fresh Story.Load() tables; re-binding and re-applying translations.");
                    SnapshotStory(curUi, curD);
                    ResolveTranslations();
                    ApplyDoubleBuffer(true);
                }

                // Independently check Story.force (e.g. set by Bot.Cli in AfterSceneLoad)
                if (CheckStoryForceOverride("LateUpdate"))
                {
                    // Story.force switch handled & refreshed
                }
                else
                {
                    // Detect language switch in Settings (Click, Enter, or Left/Right arrows)
                    int curSlot = (Story.Lang == 1) ? 1 : 0;
                    if (curSlot != _lastUnitySlot)
                    {
                        int prevModLang = _modLang;
                        Dictionary<string, string> prevTextToKey = BuildUiTextToKeyForLang(prevModLang);

                        if (Story.force >= 0)
                        {
                            _appliedStoryForce = Story.force;
                            _modLang = (Story.force == 1) ? 1 : 2;
                            ModLog.Info("CLI Story.force=" + Story.force + " active -> modLang=" + LangName(_modLang));
                        }
                        else
                        {
                            _modLang = (_modLang + 1) % 3;
                            _cfg.modLang = _modLang;
                            SaveConfig();
                            ModLog.Info("Language switched by player -> " + LangName(_modLang) + " (unitySlot=" + curSlot + ")");
                        }

                        ApplyDoubleBuffer(true);
                        RefreshVisibleUiTextsFromMap(prevTextToKey);
                    }
                }

                // F5 Live Hot-Reload (New Input System)
                if (_cfg.enableHotReload && IsF5Pressed())
                {
                    PerformHotReload();
                }
            }
            catch (Exception ex)
            {
                ModLog.Error("LateUpdate exception: " + ex);
            }
        }

        private bool CheckStoryForceOverride(string stage)
        {
            if (Story.force >= 0 && Story.force != _appliedStoryForce)
            {
                int prevModLang = _modLang;
                Dictionary<string, string> prevTextToKey = BuildUiTextToKeyForLang(prevModLang);
                _appliedStoryForce = Story.force;
                _modLang = (Story.force == 1) ? 1 : 2;
                ModLog.Info("Detected Story.force=" + Story.force + " at " + stage + " -> modLang=" + LangName(_modLang));
                ApplyDoubleBuffer(true);
                RefreshVisibleUiTextsFromMap(prevTextToKey);
                return true;
            }
            return false;
        }

        // Mirrors Bot::Cli IL: parses "-bot <int>" + "-lang <int>" from command-line args
        private static int ParseCliForcedLang()
        {
            try
            {
                string[] args = Environment.GetCommandLineArgs();
                if (args == null) return -1;
                int botIdx = Array.IndexOf(args, "-bot");
                int botNum;
                if (botIdx < 0 || botIdx + 1 >= args.Length || !int.TryParse(args[botIdx + 1], out botNum))
                    return -1;
                int langIdx = Array.IndexOf(args, "-lang");
                int langVal;
                if (langIdx >= 0 && langIdx + 1 < args.Length && int.TryParse(args[langIdx + 1], out langVal) && langVal >= 0)
                    return langVal;
            }
            catch { }
            return -1;
        }

        private bool IsF5Pressed()
        {
            try
            {
                Keyboard kb = Keyboard.current;
                if (kb != null && kb.f5Key != null)
                {
                    return kb.f5Key.wasPressedThisFrame;
                }
            }
            catch { }
            return false;
        }

        private void BindReflection()
        {
            BindingFlags staticNonPub = BindingFlags.Static | BindingFlags.NonPublic;
            BindingFlags instNonPub = BindingFlags.Instance | BindingFlags.NonPublic;

            _fiStoryD = typeof(Story).GetField("d", staticNonPub);
            _fiStoryUi = typeof(Story).GetField("ui", staticNonPub);
            _fiUiFont = typeof(Ui).GetField("font", instNonPub);
            _fiUiBold = typeof(Ui).GetField("bold", instNonPub);
            _fiUiSpr = typeof(Ui).GetField("spr", instNonPub);
            _fiBlipV = typeof(Blip).GetField("V", staticNonPub);

            Type voiceType = typeof(Blip).GetNestedType("Voice", BindingFlags.Public | BindingFlags.NonPublic);
            if (voiceType != null)
            {
                _fiVoiceCps = voiceType.GetField("cps", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
            }

            ModLog.Info(string.Format(
                "Reflection bound: Story.d={0}, Story.ui={1}, Ui.font={2}, Ui.bold={3}, Ui.spr={4}, Blip.V={5}, Voice.cps={6}",
                _fiStoryD != null, _fiStoryUi != null, _fiUiFont != null, _fiUiBold != null,
                _fiUiSpr != null, _fiBlipV != null, _fiVoiceCps != null));
        }

        private void LoadConfig(bool applyInitialLang)
        {
            _cfg = new ModConfig();
            try
            {
                if (File.Exists(_configPath))
                {
                    string raw = File.ReadAllText(_configPath, Encoding.UTF8);
                    JObject jo = JObject.Parse(raw);
                    if (jo["modVersion"] != null) _cfg.modVersion = jo["modVersion"].ToString();
                    if (jo["firstRunApplied"] != null) _cfg.firstRunApplied = (bool)jo["firstRunApplied"];
                    if (jo["modLang"] != null) _cfg.modLang = (int)jo["modLang"];
                    if (jo["cjkCpsScale"] != null) _cfg.cjkCpsScale = (float)jo["cjkCpsScale"];
                    if (jo["enableHotReload"] != null) _cfg.enableHotReload = (bool)jo["enableHotReload"];
                    if (jo["useCustomLogo"] != null) _cfg.useCustomLogo = (bool)jo["useCustomLogo"];
                    if (jo["preferredBodyFonts"] is JArray)
                        _cfg.preferredBodyFonts = ToStringArray((JArray)jo["preferredBodyFonts"], ModConfig.DefaultBodyFonts());
                    if (jo["preferredBoldFonts"] is JArray)
                        _cfg.preferredBoldFonts = ToStringArray((JArray)jo["preferredBoldFonts"], ModConfig.DefaultBoldFonts());
                }
                else
                {
                    ModLog.Warn("config.json not found; using defaults.");
                }
            }
            catch (Exception ex)
            {
                ModLog.Warn("Failed to read config.json (using defaults): " + ex.Message);
            }

            if (_cfg.modLang < 0 || _cfg.modLang > 2) _cfg.modLang = 0;
            if (_cfg.cjkCpsScale <= 0.1f || _cfg.cjkCpsScale > 3.0f) _cfg.cjkCpsScale = 0.62f;

            if (!applyInitialLang) return;

            int cliForced = (Story.force >= 0) ? Story.force : ParseCliForcedLang();
            if (cliForced >= 0)
            {
                _appliedStoryForce = cliForced;
                _modLang = (cliForced == 1) ? 1 : 2;
                ModLog.Info("CLI -bot/-lang override (" + cliForced + ") -> modLang=" + LangName(_modLang) + " (firstRunApplied untouched)");
            }
            else if (!_cfg.firstRunApplied)
            {
                _modLang = 0;
                _cfg.modLang = 0;
                _cfg.firstRunApplied = true;
                SaveConfig();
                ModLog.Info("First launch detected: auto-selected zh-CN and persisted firstRunApplied=true.");
            }
            else
            {
                _modLang = _cfg.modLang;
                ModLog.Info("Loaded persisted modLang=" + LangName(_modLang) + ", cjkCpsScale=" + _cfg.cjkCpsScale);
            }
        }

        private void SaveConfig()
        {
            try
            {
                JObject jo = new JObject();
                jo["modVersion"] = _cfg.modVersion;
                jo["firstRunApplied"] = _cfg.firstRunApplied;
                jo["modLang"] = _cfg.modLang;
                jo["cjkCpsScale"] = _cfg.cjkCpsScale;
                jo["enableHotReload"] = _cfg.enableHotReload;
                jo["useCustomLogo"] = _cfg.useCustomLogo;
                jo["preferredBodyFonts"] = new JArray(_cfg.preferredBodyFonts);
                jo["preferredBoldFonts"] = new JArray(_cfg.preferredBoldFonts);
                File.WriteAllText(_configPath, jo.ToString(Formatting.Indented) + Environment.NewLine, Utf8NoBom);
            }
            catch (Exception ex)
            {
                ModLog.Warn("Could not save config.json: " + ex.Message);
            }
        }

        private static string[] ToStringArray(JArray arr, string[] fallback)
        {
            List<string> list = new List<string>();
            for (int i = 0; i < arr.Count; i++)
            {
                string s = arr[i] != null ? arr[i].ToString().Trim() : null;
                if (!string.IsNullOrEmpty(s)) list.Add(s);
            }
            return list.Count > 0 ? list.ToArray() : fallback;
        }

        private void TryFullSetup(string stage)
        {
            if (Ui.I == null)
            {
                return;
            }

            // Force Story.Load()
            Story.HasUi("m_lang");
            Dictionary<string, Story.Line> curUi = GetStoryUi(false);
            Dictionary<string, List<Story.Line>> curD = GetStoryD(false);
            if (curUi == null || curD == null)
            {
                ModLog.Warn("TryFullSetup(" + stage + "): Story tables still null.");
                return;
            }

            CaptureFonts();
            CaptureLogos();
            CaptureBlipCps();
            LoadCustomLogo();

            SnapshotStory(curUi, curD);
            LoadTranslationFiles();
            ResolveTranslations();

            ApplyDoubleBuffer(true);
            _setupDone = true;
            ModLog.Info("Full mod setup completed at stage '" + stage + "' | Active=" + LangName(_modLang) + " | UnitySlot=" + _lastUnitySlot);
        }

        private Dictionary<string, Story.Line> GetStoryUi(bool ensureLoaded)
        {
            if (ensureLoaded) Story.HasUi("m_lang");
            if (_fiStoryUi == null) return null;
            return _fiStoryUi.GetValue(null) as Dictionary<string, Story.Line>;
        }

        private Dictionary<string, List<Story.Line>> GetStoryD(bool ensureLoaded)
        {
            if (ensureLoaded) Story.HasUi("m_lang");
            if (_fiStoryD == null) return null;
            return _fiStoryD.GetValue(null) as Dictionary<string, List<Story.Line>>;
        }

        private void SnapshotStory(Dictionary<string, Story.Line> curUi, Dictionary<string, List<Story.Line>> curD)
        {
            _boundStoryUi = curUi;
            _boundStoryD = curD;
            _origUi.Clear();
            _origD.Clear();

            foreach (KeyValuePair<string, Story.Line> kv in curUi)
            {
                Story.Line ln = kv.Value;
                if (ln == null) continue;
                OrigLine o = new OrigLine();
                o.Ru = ln.ru ?? string.Empty;
                o.En = ln.en ?? string.Empty;
                o.RuHash = ComputeNormalizedHash(o.Ru);
                _origUi[kv.Key] = o;
            }

            int totalLines = 0;
            foreach (KeyValuePair<string, List<Story.Line>> kv in curD)
            {
                List<OrigLine> list = new List<OrigLine>();
                if (kv.Value != null)
                {
                    for (int i = 0; i < kv.Value.Count; i++)
                    {
                        Story.Line ln = kv.Value[i];
                        OrigLine o = new OrigLine();
                        o.Ru = (ln != null && ln.ru != null) ? ln.ru : string.Empty;
                        o.En = (ln != null && ln.en != null) ? ln.en : string.Empty;
                        o.RuHash = ComputeNormalizedHash(o.Ru);
                        list.Add(o);
                        totalLines++;
                    }
                }
                _origD[kv.Key] = list;
            }

            ModLog.Info("Snapshotted pristine Story: " + _origUi.Count + " UI keys, " + _origD.Count + " dialogue blocks (" + totalLines + " lines).");
        }

        private void LoadTranslationFiles()
        {
            _fileUi.Clear();
            _fileDlg.Clear();
            _globalDlgByHash.Clear();
            _overrideUi.Clear();
            _overrideDlg.Clear();

            string transDir = Path.Combine(Bootstrap.ModDir, "translations");
            string uiPath = Path.Combine(transDir, "ui.json");
            string dlgPath = Path.Combine(transDir, "dialogue.json");
            string ovPath = Path.Combine(transDir, "overrides.json");

            if (File.Exists(uiPath))
            {
                try
                {
                    JObject root = JObject.Parse(File.ReadAllText(uiPath, Encoding.UTF8));
                    JObject entriesObj = (root["entries"] as JObject) ?? root;
                    foreach (JProperty prop in entriesObj.Properties())
                    {
                        if (prop.Name.StartsWith("_")) continue;
                        UiTransEntry u = new UiTransEntry();
                        if (prop.Value.Type == JTokenType.String)
                        {
                            u.Zh = prop.Value.ToString();
                        }
                        else if (prop.Value is JObject)
                        {
                            JObject eo = (JObject)prop.Value;
                            if (eo["zh"] != null) u.Zh = eo["zh"].ToString();
                            if (eo["ru_sha256"] != null) u.RuHash = eo["ru_sha256"].ToString().ToLowerInvariant();
                        }
                        if (!string.IsNullOrEmpty(u.Zh))
                        {
                            _fileUi[prop.Name] = u;
                        }
                    }
                    ModLog.Info("Loaded ui.json: " + _fileUi.Count + " UI entries.");
                }
                catch (Exception ex)
                {
                    ModLog.Error("Failed to parse ui.json: " + ex);
                }
            }
            else
            {
                ModLog.Warn("ui.json not found at " + uiPath);
            }

            if (File.Exists(dlgPath))
            {
                try
                {
                    JObject root = JObject.Parse(File.ReadAllText(dlgPath, Encoding.UTF8));
                    JObject blocksObj = (root["blocks"] as JObject) ?? root;
                    int loadedLines = 0;
                    foreach (JProperty prop in blocksObj.Properties())
                    {
                        if (prop.Name.StartsWith("_")) continue;
                        JArray arr = prop.Value as JArray;
                        if (arr == null) continue;
                        List<DlgTransEntry> list = new List<DlgTransEntry>();
                        for (int i = 0; i < arr.Count; i++)
                        {
                            JObject lo = arr[i] as JObject;
                            if (lo == null) continue;
                            DlgTransEntry de = new DlgTransEntry();
                            de.Index = (lo["index"] != null) ? (int)lo["index"] : i;
                            de.Zh = (lo["zh"] != null) ? lo["zh"].ToString() : null;
                            de.RuHash = (lo["ru_sha256"] != null) ? lo["ru_sha256"].ToString().ToLowerInvariant() : null;
                            if (!string.IsNullOrEmpty(de.Zh))
                            {
                                list.Add(de);
                                loadedLines++;
                                if (!string.IsNullOrEmpty(de.RuHash) && !_globalDlgByHash.ContainsKey(de.RuHash))
                                {
                                    _globalDlgByHash[de.RuHash] = de.Zh;
                                }
                            }
                        }
                        _fileDlg[prop.Name] = list;
                    }
                    ModLog.Info("Loaded dialogue.json: " + _fileDlg.Count + " blocks (" + loadedLines + " lines, " + _globalDlgByHash.Count + " unique hashes).");
                }
                catch (Exception ex)
                {
                    ModLog.Error("Failed to parse dialogue.json: " + ex);
                }
            }
            else
            {
                ModLog.Warn("dialogue.json not found at " + dlgPath);
            }

            if (File.Exists(ovPath))
            {
                try
                {
                    JObject root = JObject.Parse(File.ReadAllText(ovPath, Encoding.UTF8));
                    JObject oui = root["ui"] as JObject;
                    if (oui != null)
                    {
                        foreach (JProperty p in oui.Properties())
                        {
                            if (p.Name.StartsWith("_")) continue;
                            string v = p.Value != null ? p.Value.ToString() : null;
                            if (!string.IsNullOrEmpty(v)) _overrideUi[p.Name] = v;
                        }
                    }
                    JObject odlg = root["dialogue"] as JObject;
                    if (odlg != null)
                    {
                        foreach (JProperty p in odlg.Properties())
                        {
                            if (p.Name.StartsWith("_")) continue;
                            if (p.Value.Type == JTokenType.String)
                            {
                                string v = p.Value.ToString();
                                if (!string.IsNullOrEmpty(v)) _overrideDlg[p.Name] = v;
                            }
                            else if (p.Value is JObject)
                            {
                                JObject sub = (JObject)p.Value;
                                foreach (JProperty sp in sub.Properties())
                                {
                                    string v = sp.Value != null ? sp.Value.ToString() : null;
                                    if (!string.IsNullOrEmpty(v)) _overrideDlg[p.Name + ":" + sp.Name] = v;
                                }
                            }
                        }
                    }
                    ModLog.Info("Loaded overrides.json: " + _overrideUi.Count + " UI overrides, " + _overrideDlg.Count + " dialogue overrides.");
                }
                catch (Exception ex)
                {
                    ModLog.Error("Failed to parse overrides.json: " + ex);
                }
            }
        }

        private void ResolveTranslations()
        {
            _zhUi.Clear();
            _zhD.Clear();
            _missingKeys.Clear();

            int uiMatched = 0;
            int uiSourceChanged = 0;
            int dlgTier1 = 0;
            int dlgTier2 = 0;
            int dlgTier3 = 0;
            int dlgOverride = 0;

            foreach (KeyValuePair<string, OrigLine> kv in _origUi)
            {
                string key = kv.Key;
                OrigLine orig = kv.Value;
                string ov;
                if (_overrideUi.TryGetValue(key, out ov))
                {
                    _zhUi[key] = ov;
                    uiMatched++;
                    continue;
                }

                UiTransEntry ue;
                if (_fileUi.TryGetValue(key, out ue) && !string.IsNullOrEmpty(ue.Zh))
                {
                    if (!string.IsNullOrEmpty(ue.RuHash) && !string.Equals(ue.RuHash, orig.RuHash, StringComparison.OrdinalIgnoreCase))
                    {
                        uiSourceChanged++;
                        ModLog.Warn("UI source changed for key '=" + key + "' (expected " + ue.RuHash + ", game " + orig.RuHash + "); still applying key match.");
                    }
                    _zhUi[key] = ue.Zh;
                    uiMatched++;
                }
                else
                {
                    _zhUi[key] = null;
                    _missingKeys.Add("ui:" + key + " | RU=" + orig.Ru + " | EN=" + orig.En);
                }
            }

            foreach (KeyValuePair<string, List<OrigLine>> kv in _origD)
            {
                string block = kv.Key;
                List<OrigLine> origLines = kv.Value;
                List<DlgTransEntry> transBlock;
                _fileDlg.TryGetValue(block, out transBlock);

                List<string> resolved = new List<string>(origLines.Count);
                for (int i = 0; i < origLines.Count; i++)
                {
                    OrigLine orig = origLines[i];
                    string ovKey = block + ":" + i;
                    string ov;
                    if (_overrideDlg.TryGetValue(ovKey, out ov))
                    {
                        resolved.Add(ov);
                        dlgOverride++;
                        continue;
                    }

                    string matched = null;

                    if (transBlock != null)
                    {
                        // Tier 1: exact block + index + ru_sha256
                        for (int j = 0; j < transBlock.Count; j++)
                        {
                            DlgTransEntry de = transBlock[j];
                            if (de.Index == i && (string.IsNullOrEmpty(de.RuHash) || string.Equals(de.RuHash, orig.RuHash, StringComparison.OrdinalIgnoreCase)))
                            {
                                matched = de.Zh;
                                dlgTier1++;
                                break;
                            }
                        }

                        // Tier 2: block + ru_sha256 (survives line insertions/deletions)
                        if (matched == null)
                        {
                            for (int j = 0; j < transBlock.Count; j++)
                            {
                                DlgTransEntry de = transBlock[j];
                                if (!string.IsNullOrEmpty(de.RuHash) && string.Equals(de.RuHash, orig.RuHash, StringComparison.OrdinalIgnoreCase))
                                {
                                    matched = de.Zh;
                                    dlgTier2++;
                                    break;
                                }
                            }
                        }
                    }

                    // Tier 3: global ru_sha256 fallback (survives block renames)
                    if (matched == null)
                    {
                        string gzh;
                        if (_globalDlgByHash.TryGetValue(orig.RuHash, out gzh))
                        {
                            matched = gzh;
                            dlgTier3++;
                        }
                    }

                    if (matched != null)
                    {
                        resolved.Add(matched);
                    }
                    else
                    {
                        resolved.Add(null);
                        _missingKeys.Add("dlg:" + block + ":" + i + " | RU=" + orig.Ru + " | EN=" + orig.En);
                    }
                }
                _zhD[block] = resolved;
            }

            ModLog.Info(string.Format(
                "Resolved translations: UI={0}/{1} (srcChanged={2}), Dlg Tier1={3}, Tier2={4}, Tier3={5}, Override={6}, Missing={7}",
                uiMatched, _origUi.Count, uiSourceChanged, dlgTier1, dlgTier2, dlgTier3, dlgOverride, _missingKeys.Count));

            WriteMissingKeysLog();
        }

        private void WriteMissingKeysLog()
        {
            try
            {
                if (_missingKeys.Count == 0)
                {
                    if (File.Exists(_missingLogPath)) File.Delete(_missingLogPath);
                    return;
                }
                List<string> lines = new List<string>(_missingKeys);
                lines.Sort(StringComparer.Ordinal);
                StringBuilder sb = new StringBuilder();
                sb.AppendLine("# Untranslated or newly added keys detected at runtime (" + lines.Count + " entries)");
                sb.AppendLine("# Run 同步游戏更新.bat to export new_or_changed.json for translation.");
                for (int i = 0; i < lines.Count; i++) sb.AppendLine(lines[i]);
                File.WriteAllText(_missingLogPath, sb.ToString(), Utf8NoBom);
                ModLog.Warn("Wrote " + lines.Count + " untranslated keys to missing_keys.log");
            }
            catch (Exception ex)
            {
                ModLog.Warn("Could not write missing_keys.log: " + ex.Message);
            }
        }

        private static string GetTextForLang(OrigLine orig, string zh, int langId)
        {
            if (langId == 0)
            {
                if (!string.IsNullOrEmpty(zh)) return zh;
                return !string.IsNullOrEmpty(orig.En) ? orig.En : orig.Ru;
            }
            if (langId == 1) return orig.En;
            return orig.Ru;
        }

        // Builds exact rendered text -> UI key map for a specific language ID (used to refresh
        // non-row static labels like Pause->Settings 'head' and Main->Settings 'by' on Left/Right).
        private Dictionary<string, string> BuildUiTextToKeyForLang(int langId)
        {
            Dictionary<string, string> map = new Dictionary<string, string>();
            foreach (KeyValuePair<string, OrigLine> kv in _origUi)
            {
                string zh;
                _zhUi.TryGetValue(kv.Key, out zh);
                string raw = GetTextForLang(kv.Value, zh, langId);
                if (string.IsNullOrEmpty(raw)) continue;
                string rendered = raw.Replace("\\n", "\n");
                if (!map.ContainsKey(rendered))
                    map[rendered] = kv.Key;
            }
            return map;
        }

        private int RefreshVisibleUiTextsFromMap(Dictionary<string, string> prevTextToKey)
        {
            if (prevTextToKey == null || prevTextToKey.Count == 0) return 0;
            if (Ui.I == null || Ui.I.root == null || _boundStoryUi == null) return 0;

            Text[] texts = Ui.I.root.GetComponentsInChildren<Text>(true);
            int refreshed = 0;
            for (int i = 0; i < texts.Length; i++)
            {
                Text t = texts[i];
                if (t == null || string.IsNullOrEmpty(t.text)) continue;
                string key;
                if (prevTextToKey.TryGetValue(t.text, out key))
                {
                    Story.Line ln;
                    if (_boundStoryUi.TryGetValue(key, out ln))
                    {
                        string nextText = ln.Text;
                        if (t.text != nextText)
                        {
                            t.text = nextText;
                            t.SetAllDirty();
                            refreshed++;
                        }
                    }
                }
            }
            return refreshed;
        }

        private void ApplyDoubleBuffer(bool refreshVisuals)
        {
            if (_boundStoryUi == null || _boundStoryD == null) return;

            int unitySlot = (Story.Lang == 1) ? 1 : 0;
            int curLang = _modLang;
            int nextLang = (_modLang + 1) % 3;

            foreach (KeyValuePair<string, Story.Line> kv in _boundStoryUi)
            {
                OrigLine orig;
                if (!_origUi.TryGetValue(kv.Key, out orig)) continue;
                string zh;
                _zhUi.TryGetValue(kv.Key, out zh);

                string activeText = GetTextForLang(orig, zh, curLang);
                string nextText = GetTextForLang(orig, zh, nextLang);

                if (unitySlot == 1)
                {
                    kv.Value.en = activeText;
                    kv.Value.ru = nextText;
                }
                else
                {
                    kv.Value.ru = activeText;
                    kv.Value.en = nextText;
                }
            }

            foreach (KeyValuePair<string, List<Story.Line>> kv in _boundStoryD)
            {
                List<OrigLine> origList;
                if (!_origD.TryGetValue(kv.Key, out origList)) continue;
                List<string> zhList;
                _zhD.TryGetValue(kv.Key, out zhList);

                List<Story.Line> lines = kv.Value;
                int count = Math.Min(lines.Count, origList.Count);
                for (int i = 0; i < count; i++)
                {
                    string zh = (zhList != null && i < zhList.Count) ? zhList[i] : null;
                    string activeText = GetTextForLang(origList[i], zh, curLang);
                    string nextText = GetTextForLang(origList[i], zh, nextLang);

                    if (unitySlot == 1)
                    {
                        lines[i].en = activeText;
                        lines[i].ru = nextText;
                    }
                    else
                    {
                        lines[i].ru = activeText;
                        lines[i].en = nextText;
                    }
                }
            }

            ApplyLogoDoubleBuffer(unitySlot, curLang, nextLang);
            ApplyFontsForLang(curLang == 0);
            ApplyBlipCpsForLang(curLang == 0);

            _lastUnitySlot = unitySlot;

            if (refreshVisuals)
            {
                RefreshActiveVisuals(GetLogoForLang(curLang));
            }
        }

        private void CaptureFonts()
        {
            if (_fontsCaptured || Ui.I == null || _fiUiFont == null || _fiUiBold == null) return;
            _origFont = _fiUiFont.GetValue(Ui.I) as Font;
            _origBold = _fiUiBold.GetValue(Ui.I) as Font;
            if (_origFont != null) _origBodyNames = CloneStrings(_origFont.fontNames);
            if (_origBold != null) _origBoldNames = CloneStrings(_origBold.fontNames);
            _fontsCaptured = (_origFont != null && _origBold != null);
            ModLog.Info("Captured original fonts: font=" + (_origFont != null ? _origFont.name : "null") +
                        ", bold=" + (_origBold != null ? _origBold.name : "null"));
        }

        private void OnFontTextureRebuilt(Font f)
        {
            if (f == null) return;
            if (f == _tier2Body || f == _tier2Bold)
            {
                EnforcePointFilter(f);
            }
        }

        private static void EnforcePointFilter(Font f)
        {
            if (f == null) return;
            try
            {
                if (f.material != null && f.material.mainTexture != null)
                {
                    f.material.mainTexture.filterMode = FilterMode.Point;
                }
            }
            catch { }
        }

        private void ReleaseTier2Fonts()
        {
            if (_usingTier2 && _fontsCaptured && Ui.I != null)
            {
                _fiUiFont.SetValue(Ui.I, _origFont);
                _fiUiBold.SetValue(Ui.I, _origBold);
                SwapSceneTextFonts(_origFont, _origBold);
                _usingTier2 = false;
            }
            if (_tier2Bold != null && _tier2Bold != _tier2Body)
            {
                UnityEngine.Object.Destroy(_tier2Bold);
            }
            if (_tier2Body != null)
            {
                UnityEngine.Object.Destroy(_tier2Body);
            }
            _tier2Body = null;
            _tier2Bold = null;
        }

        private void ApplyFontsForLang(bool useZh)
        {
            if (!_fontsCaptured || Ui.I == null) return;
            if (useZh == _cjkFontsActive) return;

            if (useZh)
            {
                // Tier 1: mutate SoupPixel.fontNames & SoupPixelBold.fontNames in-place (preserves HintedRaster + pixel ASCII)
                string[] bodyChain = PrependFontName(_origFont.name, _cfg.preferredBodyFonts);
                string[] boldChain = PrependFontName(_origBold.name, _cfg.preferredBoldFonts);
                _origFont.fontNames = bodyChain;
                _origBold.fontNames = boldChain;

                int bw, bh, badv, bdw, bdh, bdadv;
                bool bodyOk = ProbeCjkGlyph(_origFont, '\u6C64', 12, out bw, out bh, out badv);
                bool boldOk = ProbeCjkGlyph(_origBold, '\u6C64', 12, out bdw, out bdh, out bdadv);

                if (bodyOk && boldOk)
                {
                    _usingTier2 = false;
                    _fiUiFont.SetValue(Ui.I, _origFont);
                    _fiUiBold.SetValue(Ui.I, _origBold);
                    SwapSceneTextFonts(_origFont, _origBold);
                    ModLog.Info(string.Format(
                        "[Font] Tier 1 SUCCESS (in-place HintedRaster fontNames): body '汤'@12={0}x{1}(adv={2}), bold '汤'@12={3}x{4}(adv={5})",
                        bw, bh, badv, bdw, bdh, bdadv));
                }
                else
                {
                    // Tier 2 Auto-Probe Fail-Safe: CreateDynamicFontFromOSFont with FilterMode.Point
                    ModLog.Warn(string.Format(
                        "[Font] Tier 1 probe failed (bodyOk={0} {1}x{2}, boldOk={3} {4}x{5}); activating Tier 2 OSFont fallback.",
                        bodyOk, bw, bh, boldOk, bdw, bdh));
                    RestoreOrigFontNames();

                    if (_tier2Body == null || _tier2Bold == null)
                    {
                        string[] installed = Font.GetOSInstalledFontNames();
                        string[] matchedBody = MatchInstalledFonts(installed, _cfg.preferredBodyFonts);
                        string[] matchedBold = MatchInstalledFonts(installed, _cfg.preferredBoldFonts);

                        if (matchedBody.Length > 0)
                        {
                            _tier2Body = Font.CreateDynamicFontFromOSFont(matchedBody, 12);
                            _tier2Body.hideFlags = HideFlags.HideAndDontSave;
                            EnforcePointFilter(_tier2Body);
                        }
                        if (matchedBold.Length > 0)
                        {
                            _tier2Bold = Font.CreateDynamicFontFromOSFont(matchedBold, 12);
                            _tier2Bold.hideFlags = HideFlags.HideAndDontSave;
                            EnforcePointFilter(_tier2Bold);
                        }
                        if (_tier2Bold == null) _tier2Bold = _tier2Body;

                        ModLog.Info("[Font] Tier 2 matched OS body fonts: " + string.Join(", ", matchedBody));
                        ModLog.Info("[Font] Tier 2 matched OS bold fonts: " + string.Join(", ", matchedBold));
                    }

                    if (_tier2Body != null)
                    {
                        int t2w, t2h, t2adv;
                        bool t2Ok = ProbeCjkGlyph(_tier2Body, '\u6C64', 12, out t2w, out t2h, out t2adv);
                        EnforcePointFilter(_tier2Body);
                        EnforcePointFilter(_tier2Bold);
                        _usingTier2 = true;
                        _fiUiFont.SetValue(Ui.I, _tier2Body);
                        _fiUiBold.SetValue(Ui.I, _tier2Bold != null ? _tier2Bold : _tier2Body);
                        SwapSceneTextFonts(_tier2Body, _tier2Bold != null ? _tier2Bold : _tier2Body);
                        ModLog.Info(string.Format(
                            "[Font] Tier 2 ACTIVE (FilterMode.Point): probe '汤'@12 ok={0} {1}x{2}(adv={3})",
                            t2Ok, t2w, t2h, t2adv));
                    }
                    else
                    {
                        ModLog.Error("[Font] Tier 2 failed: no CJK OS font found on this system!");
                    }
                }
                _cjkFontsActive = true;
            }
            else
            {
                RestoreOrigFontNames();
                if (_usingTier2)
                {
                    _fiUiFont.SetValue(Ui.I, _origFont);
                    _fiUiBold.SetValue(Ui.I, _origBold);
                    SwapSceneTextFonts(_origFont, _origBold);
                    _usingTier2 = false;
                }
                else
                {
                    DirtyAllUiTexts();
                }
                _cjkFontsActive = false;
                ModLog.Info("[Font] Restored original SoupPixel / SoupPixelBold for non-CJK language.");
            }
        }

        private void RestoreOrigFontNames()
        {
            if (_origFont != null && _origBodyNames != null) _origFont.fontNames = CloneStrings(_origBodyNames);
            if (_origBold != null && _origBoldNames != null) _origBold.fontNames = CloneStrings(_origBoldNames);
        }

        private void SwapSceneTextFonts(Font bodyFont, Font boldFont)
        {
            if (Ui.I == null || Ui.I.root == null) return;
            Text[] texts = Ui.I.root.GetComponentsInChildren<Text>(true);
            for (int i = 0; i < texts.Length; i++)
            {
                Text t = texts[i];
                if (t == null) continue;
                bool isBold = (t.font == _origBold || (_tier2Bold != null && t.font == _tier2Bold && _tier2Bold != _tier2Body));
                t.font = isBold ? boldFont : bodyFont;
                t.FontTextureChanged();
                t.SetAllDirty();
            }
        }

        private void DirtyAllUiTexts()
        {
            if (Ui.I == null || Ui.I.root == null) return;
            Text[] texts = Ui.I.root.GetComponentsInChildren<Text>(true);
            for (int i = 0; i < texts.Length; i++)
            {
                if (texts[i] == null) continue;
                texts[i].FontTextureChanged();
                texts[i].SetAllDirty();
            }
        }

        private static bool ProbeCjkGlyph(Font f, char ch, int size, out int w, out int h, out int adv)
        {
            w = 0; h = 0; adv = 0;
            if (f == null) return false;
            try
            {
                f.RequestCharactersInTexture(ch.ToString(), size, FontStyle.Normal);
                CharacterInfo ci;
                if (!f.GetCharacterInfo(ch, out ci, size, FontStyle.Normal)) return false;
                w = ci.glyphWidth;
                h = ci.glyphHeight;
                adv = ci.advance;
                return w > 0 && h > 0;
            }
            catch (Exception ex)
            {
                ModLog.Warn("ProbeCjkGlyph error on '" + f.name + "': " + ex.Message);
                return false;
            }
        }

        private static string[] PrependFontName(string first, string[] rest)
        {
            List<string> list = new List<string>();
            if (!string.IsNullOrEmpty(first)) list.Add(first);
            if (rest != null)
            {
                for (int i = 0; i < rest.Length; i++)
                {
                    if (!string.IsNullOrEmpty(rest[i]) && !list.Contains(rest[i]))
                        list.Add(rest[i]);
                }
            }
            return list.ToArray();
        }

        private static string[] MatchInstalledFonts(string[] installed, string[] preferred)
        {
            List<string> result = new List<string>();
            if (installed == null || installed.Length == 0) return result.ToArray();

            Dictionary<string, string> exactMap = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            for (int i = 0; i < installed.Length; i++)
            {
                if (!string.IsNullOrEmpty(installed[i]) && !exactMap.ContainsKey(installed[i]))
                    exactMap[installed[i]] = installed[i];
            }

            if (preferred != null)
            {
                for (int i = 0; i < preferred.Length; i++)
                {
                    string real;
                    if (exactMap.TryGetValue(preferred[i], out real) && !result.Contains(real))
                        result.Add(real);
                }
            }

            if (result.Count == 0)
            {
                string[] keywords = new string[] { "SimSun", "YaHei", "Song", "Hei", "Gothic", "CJK", "Han", "Pixel", "PingFang", "KaiTi" };
                for (int i = 0; i < installed.Length; i++)
                {
                    string nm = installed[i];
                    if (string.IsNullOrEmpty(nm)) continue;
                    for (int k = 0; k < keywords.Length; k++)
                    {
                        if (nm.IndexOf(keywords[k], StringComparison.OrdinalIgnoreCase) >= 0)
                        {
                            if (!result.Contains(nm)) result.Add(nm);
                            break;
                        }
                    }
                }
            }
            return result.ToArray();
        }

        private static string[] CloneStrings(string[] src)
        {
            if (src == null) return new string[0];
            string[] copy = new string[src.Length];
            Array.Copy(src, copy, src.Length);
            return copy;
        }

        private void CaptureLogos()
        {
            if (_logosCaptured || Ui.I == null) return;
            _origLogoRu = Ui.I.S("logo_ru");
            _origLogoEn = Ui.I.S("logo_en");
            _logosCaptured = (_origLogoRu != null || _origLogoEn != null);
            ModLog.Info("Captured original logos: logo_ru=" +
                        (_origLogoRu != null ? (_origLogoRu.rect.width + "x" + _origLogoRu.rect.height) : "null") +
                        ", logo_en=" +
                        (_origLogoEn != null ? (_origLogoEn.rect.width + "x" + _origLogoEn.rect.height) : "null"));
        }

        private void LoadCustomLogo()
        {
            if (!_cfg.useCustomLogo)
            {
                _customLogoZh = null;
                return;
            }

            string path = Path.Combine(Path.Combine(Bootstrap.ModDir, "assets"), "logo_zh.png");
            if (!File.Exists(path))
            {
                string alt = Path.Combine(Bootstrap.ModDir, "logo_zh.png");
                if (File.Exists(alt)) path = alt;
            }

            if (!File.Exists(path))
            {
                ModLog.Info("Custom logo_zh.png not found (optional); will fall back to logo_en when zh-CN is active.");
                _customLogoZh = null;
                return;
            }

            try
            {
                byte[] bytes = File.ReadAllBytes(path);
                if (_customLogoTex != null) UnityEngine.Object.Destroy(_customLogoTex);
                if (_customLogoZh != null) UnityEngine.Object.Destroy(_customLogoZh);

                Texture2D tex = new Texture2D(2, 2, TextureFormat.RGBA32, false);
                tex.hideFlags = HideFlags.HideAndDontSave;
                if (!ImageConversion.LoadImage(tex, bytes, false))
                {
                    UnityEngine.Object.Destroy(tex);
                    ModLog.Error("ImageConversion.LoadImage failed for " + path);
                    _customLogoZh = null;
                    return;
                }
                tex.filterMode = FilterMode.Point;
                tex.wrapMode = TextureWrapMode.Clamp;

                Sprite sp = Sprite.Create(
                    tex,
                    new Rect(0f, 0f, tex.width, tex.height),
                    new Vector2(0.5f, 0.5f),
                    100f,
                    0u,
                    SpriteMeshType.FullRect,
                    Vector4.zero);
                sp.name = "logo_zh";
                sp.hideFlags = HideFlags.HideAndDontSave;

                _customLogoTex = tex;
                _customLogoZh = sp;
                ModLog.Info("Loaded custom pixel-art logo_zh.png: " + tex.width + "x" + tex.height + " RGBA32 Point (" + path + ")");
            }
            catch (Exception ex)
            {
                ModLog.Error("Failed loading logo_zh.png: " + ex);
                _customLogoZh = null;
            }
        }

        private Sprite GetLogoForLang(int langId)
        {
            if (langId == 0)
            {
                if (_customLogoZh != null) return _customLogoZh;
                return _origLogoEn != null ? _origLogoEn : _origLogoRu;
            }
            if (langId == 1) return _origLogoEn != null ? _origLogoEn : _origLogoRu;
            return _origLogoRu != null ? _origLogoRu : _origLogoEn;
        }

        private void ApplyLogoDoubleBuffer(int unitySlot, int curLang, int nextLang)
        {
            if (!_logosCaptured || Ui.I == null || _fiUiSpr == null) return;
            Dictionary<string, Sprite> sprDict = _fiUiSpr.GetValue(Ui.I) as Dictionary<string, Sprite>;
            if (sprDict == null) return;

            Sprite activeLogo = GetLogoForLang(curLang);
            Sprite nextLogo = GetLogoForLang(nextLang);
            if (unitySlot == 1)
            {
                if (activeLogo != null) sprDict["logo_en"] = activeLogo;
                if (nextLogo != null) sprDict["logo_ru"] = nextLogo;
            }
            else
            {
                if (activeLogo != null) sprDict["logo_ru"] = activeLogo;
                if (nextLogo != null) sprDict["logo_en"] = nextLogo;
            }
        }

        private void RefreshActiveVisuals(Sprite activeLogo)
        {
            try
            {
                Ui.RefreshLang();
            }
            catch { }

            if (Ui.I == null || Ui.I.root == null) return;

            if (activeLogo != null)
            {
                Image[] imgs = Ui.I.root.GetComponentsInChildren<Image>(true);
                for (int i = 0; i < imgs.Length; i++)
                {
                    Image img = imgs[i];
                    if (img == null || img.gameObject == null) continue;
                    string n = img.gameObject.name;
                    if (n == "logo_ru" || n == "logo_en")
                    {
                        img.sprite = activeLogo;
                        img.rectTransform.sizeDelta = new Vector2(activeLogo.rect.width, activeLogo.rect.height);
                        img.SetAllDirty();
                    }
                }
            }

            DirtyAllUiTexts();
        }

        private void CaptureBlipCps()
        {
            if (_blipCaptured || _fiBlipV == null || _fiVoiceCps == null) return;
            IDictionary dict = _fiBlipV.GetValue(null) as IDictionary;
            if (dict == null) return;

            _origBlipCps.Clear();
            foreach (DictionaryEntry de in dict)
            {
                if (de.Key is char && de.Value != null)
                {
                    float cps = (float)_fiVoiceCps.GetValue(de.Value);
                    _origBlipCps[(char)de.Key] = cps;
                }
            }
            _blipCaptured = _origBlipCps.Count > 0;
            if (_blipCaptured)
            {
                StringBuilder sb = new StringBuilder();
                foreach (KeyValuePair<char, float> kv in _origBlipCps)
                {
                    if (sb.Length > 0) sb.Append(", ");
                    sb.Append(kv.Key).Append("=").Append(kv.Value.ToString("F1"));
                }
                ModLog.Info("Captured Blip.V original CPS: " + sb.ToString());
            }
        }

        private void ApplyBlipCpsForLang(bool useZh)
        {
            if (!_blipCaptured || _fiBlipV == null || _fiVoiceCps == null) return;
            bool shouldScale = useZh && Math.Abs(_cfg.cjkCpsScale - 1.0f) > 0.001f;
            if (shouldScale == _blipScaled && !useZh) return;

            IDictionary dict = _fiBlipV.GetValue(null) as IDictionary;
            if (dict == null) return;

            float mult = shouldScale ? _cfg.cjkCpsScale : 1.0f;
            foreach (DictionaryEntry de in dict)
            {
                if (de.Key is char && de.Value != null)
                {
                    float baseCps;
                    if (_origBlipCps.TryGetValue((char)de.Key, out baseCps))
                    {
                        _fiVoiceCps.SetValue(de.Value, baseCps * mult);
                    }
                }
            }
            _blipScaled = shouldScale;
            ModLog.Info("Applied Blip.V CPS scale=" + mult.ToString("F2") + " (useZh=" + useZh + ")");
        }

        private void PerformHotReload()
        {
            ModLog.Info("=== F5 Live Hot-Reload triggered ===");

            Dictionary<string, string> prevTextToKey = BuildUiTextToKeyForLang(_modLang);

            LoadConfig(false);
            LoadCustomLogo();
            LoadTranslationFiles();
            ResolveTranslations();

            // Cleanly tear down cached Tier 2 fonts so edited preferredBodyFonts/preferredBoldFonts take effect
            ReleaseTier2Fonts();
            _cjkFontsActive = false;

            ApplyDoubleBuffer(true);
            int refreshed = RefreshVisibleUiTextsFromMap(prevTextToKey);
            ModLog.Info("Hot-reload updated " + refreshed + " visible UI.Text components in-place.");

            try
            {
                Ui.Toast(_modLang == 0 ? "\u5DF2\u70ED\u91CD\u8F7D\u6C49\u5316" : "Localization reloaded");
            }
            catch { }
        }

        private static string ComputeNormalizedHash(string s)
        {
            if (s == null) s = string.Empty;
            string norm = s.Trim().Replace("\u2026", "...");
            using (SHA256 sha = SHA256.Create())
            {
                byte[] bytes = sha.ComputeHash(Encoding.UTF8.GetBytes(norm));
                StringBuilder sb = new StringBuilder(16);
                for (int i = 0; i < 8; i++)
                {
                    sb.Append(bytes[i].ToString("x2"));
                }
                return sb.ToString();
            }
        }

        private static string LangName(int langId)
        {
            if (langId == 0) return "zh-CN";
            if (langId == 1) return "en";
            return "ru";
        }
    }
}
