#!/usr/bin/env python3
"""Turns a clean ZalithLauncher2 checkout (pinned commit) into OTT Roleplay (GPL-3.0, unofficial modified version).
usage: apply.py <path-to-upstream-checkout>"""
import json, os, re, shutil, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(sys.argv[1]).resolve()
APP = ROOT / "ZalithLauncher"
MAIN = APP / "src/main"
JAVA = MAIN / "java/com/movtery/zalithlauncher"
RES = MAIN / "res"


def sub(path, old, new, count=1):
    s = path.read_text(encoding="utf-8")
    if s.count(old) != count:
        sys.exit(f"patch failed: {path.name}: expected {count} of {old!r}, found {s.count(old)}")
    path.write_text(s.replace(old, new), encoding="utf-8")


def kt(value):
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$") + '"'


panel = os.environ.get("OTT_PANEL_URL", "").strip().rstrip("/")
address = os.environ.get("OTT_SERVER_ADDRESS", "").strip()
source = os.environ.get("OTT_SOURCE_URL", "").strip() or "https://github.com/ZalithLauncher/ZalithLauncher2"
if panel and not panel.startswith("https://"):
    sys.exit("OTT_PANEL_URL must start with https://")
if address and not re.fullmatch(r"[A-Za-z0-9.\-]+(:\d{1,5})?", address):
    sys.exit("OTT_SERVER_ADDRESS is not a valid host[:port]")

# 1) name, id, links
props = APP / "gradle.properties"
s = props.read_text(encoding="utf-8")
for key, value in (("launcher_name", "OTTRoleplay"), ("launcher_app_name", "OTT Roleplay"),
                   ("launcher_short_name", "OTT"), ("url_home", source)):
    s, n = re.subn(rf"(?m)^{key}=.*$", lambda m: f"{key}={value}", s)
    if n != 1:
        sys.exit("patch failed: gradle.properties " + key)
props.write_text(s, encoding="utf-8")
gradle = APP / "build.gradle.kts"
sub(gradle, "applicationId = zalithPackageName", 'applicationId = "ir.ott.roleplay"')
sub(gradle, 'applicationIdSuffix = ".v2"', "")
# release builds are signed with your own key, never the upstream one
sub(gradle, 'storeFile = file("zalith_launcher.jks")', 'storeFile = file("ott.jks")')
sub(gradle, 'keyAlias = "movtery_zalith"\n', 'keyAlias = "ott"\n')

# 2) OTT code
ott = JAVA / "ott"
ott.mkdir(exist_ok=True)
shutil.copy(HERE / "files/OttHero.kt", ott / "OttHero.kt")
shutil.copy(HERE / "files/OttIntro.kt", ott / "OttIntro.kt")
(ott / "OttConfig.kt").write_text(
    "package com.movtery.zalithlauncher.ott\n\nobject OttConfig {\n"
    f"    const val PANEL_URL = {kt(panel)}\n    const val SERVER_ADDRESS = {kt(address)}\n"
    '    const val MC_VERSION = "1.21.1"\n}\n', encoding="utf-8")

# 3) home screen
screen = JAVA / "ui/screens/content/LauncherScreen.kt"
sub(screen, "                    ContentMenu(\n                        modifier = Modifier\n",
    """                    ContentMenu(
                        hero = {
                            com.movtery.zalithlauncher.ott.OttHero(
                                onPlay = onQuickPlayServer,
                                onInstall = {
                                    backStackViewModel.navigateToDownload()
                                    backStackViewModel.downloadGameScreen.navigateTo(
                                        NormalNavKey.DownloadGame.Addons(
                                            gameVersion = com.movtery.zalithlauncher.ott.OttConfig.MC_VERSION,
                                            type = com.movtery.zalithlauncher.game.versioninfo.MinecraftVersion.Type.Release,
                                        )
                                    )
                                },
                                onOpenShop = { url ->
                                    backStackViewModel.mainScreen.navigateTo(NormalNavKey.WebScreen(url))
                                }
                            )
                        },
                        modifier = Modifier
""")
sub(screen, "    onOpenVersionSettings: (Version) -> Unit,\n    modifier: Modifier = Modifier,\n) {",
    "    onOpenVersionSettings: (Version) -> Unit,\n    modifier: Modifier = Modifier,\n    hero: @Composable () -> Unit = {},\n) {")
sub(screen, """        HomeGrid(
            state = gridState,
            isVisible = isVisible,
            modifier = modifier
                .fillMaxSize()
                .animated(ctx)
        )""", """        Column(modifier = modifier.fillMaxSize()) {
            hero()
            HomeGrid(
                state = gridState,
                isVisible = isVisible,
                modifier = Modifier
                    .fillMaxWidth()
                    .weight(1f)
                    .animated(ctx)
            )
        }""")
sub(screen, "import com.movtery.zalithlauncher.R\n",
    "import com.movtery.zalithlauncher.R\nimport com.movtery.zalithlauncher.ui.screens.content.navigateToDownload\n")

# 4) default theme (users can still change it)
settings = JAVA / "setting/LauncherSettings.kt"
sub(settings, """        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) ColorThemeType.DYNAMIC
        else ColorThemeType.EMBERMIRE
""", "        ColorThemeType.CUSTOM\n")
sub(settings, 'intSetting("launcherCustomColor", Color.Blue.toArgb())',
    'intSetting("launcherCustomColor", 0xFF7C3AED.toInt())')

# 5) never offer the upstream APK as an "update"
activity = JAVA / "ui/activities/MainActivity.kt"
sub(activity, "launcherUpgradeViewModel.checkOnAppStart()", "Unit")
sub(activity, "    private fun checkUpdate() {\n", "    private fun checkUpdate() {\n        if (true) return\n")

# 6) icon
for old in RES.glob("mipmap-*dpi/ic_launcher*.webp"):
    old.unlink()
for name in ("ic_launcher_foreground", "ic_launcher_monochrome"):
    for old in RES.glob(f"drawable*/{name}.*"):
        old.unlink()
    shutil.copy(HERE / f"files/{name}.xml", RES / f"drawable/{name}.xml")
for old in RES.glob("drawable*/img_launcher.*"):
    old.unlink()
shutil.copy(HERE / "files/ic_launcher_foreground.xml", RES / "drawable/img_launcher.xml")
colors = [p for p in RES.glob("values*/*.xml") if 'name="ic_launcher_background"' in p.read_text(encoding="utf-8")]
for p in colors:
    s = p.read_text(encoding="utf-8")
    p.write_text(re.sub(r'(<color name="ic_launcher_background">)[^<]*', r"\g<1>#0B0716", s), encoding="utf-8")

# 7) Persian everywhere, whatever the phone language: it replaces the default strings
fa = json.loads((HERE / "files/fa.json").read_text(encoding="utf-8"))


def android_escape(text):
    if "<![CDATA[" in text or (text.startswith('"') and text.endswith('"') and len(text) > 1):
        return text
    text = re.sub(r"&(?!\w+;|#)", "&amp;", text)
    parts = re.split(r"(<[^>]*>)", text)  # leave markup attributes alone
    return "".join(p if p.startswith("<") else re.sub(r"(?<!\\)(['\"])", r"\\\1", p) for p in parts)


entry = re.compile(r'(<(string|plurals|string-array)\s+name="([^"]+)"[^>]*?(?<!/)>)(.*?)(</\2>)', re.S)


def translate(m):
    head, tag, name, inner, tail = m.groups()
    if tag == "string":
        return head + (android_escape(fa[name]) if name in fa else inner) + tail
    index = iter(range(10000))

    def item(i):
        key = f"{name}#{next(index)}"
        return i.group(1) + (android_escape(fa[key]) if key in fa else i.group(2)) + i.group(3)

    return head + re.sub(r"(<item[^>]*>)(.*?)(</item>)", item, inner, flags=re.S) + tail


for filename in ("strings.xml", "terracotta.xml"):
    path = RES / "values" / filename
    s = re.sub(r"<!--.*?-->", "", path.read_text(encoding="utf-8"), flags=re.S)
    path.write_text(entry.sub(translate, s), encoding="utf-8")
    for other in RES.glob("values-*/" + filename):
        other.unlink()

# 8) no "test version" card (the licence-required "unofficial" line stays on the OTT banner)
sub(JAVA / "ui/screens/content/home/HomeCards.kt",
    "        if (BuildConfig.DEBUG) {\n            add(debugWarningCard())\n        }\n", "")

# 9) CurseForge refuses requests without a private API key; Modrinth works without one
if not os.environ.get("CURSEFORGE_API_KEY"):
    misc = JAVA / "setting/MiscSettings.kt"
    s = misc.read_text(encoding="utf-8")
    s, n = re.subn(r'(enumSetting\("search\w+Platform", )Platform\.CURSEFORGE', r"\g<1>Platform.MODRINTH", s)
    if n != 4:
        sys.exit("patch failed: default platform")
    misc.write_text(s, encoding="utf-8")
    sub(JAVA / "ui/screens/content/download/addon/search/SearchIdScreen.kt",
        "var platform by mutableStateOf(Platform.CURSEFORGE)", "var platform by mutableStateOf(Platform.MODRINTH)")

# 10) start animation and splash icon
sub(activity, "                ObserveFullScreenSetting(LauncherSettings.launcherFullScreen.state)\n",
    """                ObserveFullScreenSetting(LauncherSettings.launcherFullScreen.state)
                com.movtery.zalithlauncher.ott.OttIntro(Modifier.fillMaxSize().zIndex(100f))
""")
sub(activity, "import androidx.compose.ui.Modifier\n", "import androidx.compose.ui.Modifier\nimport androidx.compose.ui.zIndex\n")
shutil.copy(HERE / "files/ic_launcher_foreground.xml", RES / "drawable/splash_launcher.xml")
# 11) animated background (a picture or video chosen by the player still wins) and dark look
shutil.copy(HERE / "files/OttBackground.kt", ott / "OttBackground.kt")
main_screen = JAVA / "ui/screens/main/MainScreen.kt"
sub(main_screen, """    } else backgroundColor()
""", """    } else if (com.movtery.zalithlauncher.setting.enums.isLauncherInDarkTheme()) {
        backgroundColor().copy(alpha = 0.12f)
    } else backgroundColor()
""")
sub(activity, """                    Background(
                        modifier = Modifier.fillMaxSize(),
                        viewModel = backgroundViewModel
                    )
""", """                    Background(
                        modifier = Modifier.fillMaxSize(),
                        viewModel = backgroundViewModel
                    )
                    if (!backgroundViewModel.isValid &&
                        com.movtery.zalithlauncher.setting.enums.isLauncherInDarkTheme()
                    ) {
                        com.movtery.zalithlauncher.ott.OttBackground(Modifier.fillMaxSize())
                    }
""")
# cards become translucent so the world shows through them
sub(JAVA / "viewmodel/BackgroundViewModel.kt",
    "return LocalBackgroundViewModel.current?.isValid == true && LauncherSettings.launcherBackgroundOpacity.state < 100",
    "return LauncherSettings.launcherBackgroundOpacity.state < 100")
sub(settings, 'enumSetting("launcherDarkMode", DarkMode.FollowSystem)', 'enumSetting("launcherDarkMode", DarkMode.Enable)')
print("OTT Roleplay patches applied")
