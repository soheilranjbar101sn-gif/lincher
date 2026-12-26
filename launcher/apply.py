#!/usr/bin/env python3
"""Turns a clean ZalithLauncher2 checkout (pinned commit) into OTT Roleplay (GPL-3.0, unofficial modified version).
usage: apply.py <path-to-upstream-checkout>"""
import os, re, shutil, sys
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
    shutil.copy(HERE / "files/ic_launcher_foreground.xml", RES / f"drawable/{name}.xml")
for old in RES.glob("drawable*/img_launcher.*"):
    old.unlink()
shutil.copy(HERE / "files/ic_launcher_foreground.xml", RES / "drawable/img_launcher.xml")
colors = [p for p in RES.glob("values*/*.xml") if 'name="ic_launcher_background"' in p.read_text(encoding="utf-8")]
for p in colors:
    s = p.read_text(encoding="utf-8")
    p.write_text(re.sub(r'(<color name="ic_launcher_background">)[^<]*', r"\g<1>#0B0716", s), encoding="utf-8")

# 7) Persian menus (anything not listed falls back to English)
fa = RES / "values-fa"
fa.mkdir(exist_ok=True)
shutil.copy(HERE / "files/strings-fa.xml", fa / "strings.xml")
print("OTT Roleplay patches applied")
