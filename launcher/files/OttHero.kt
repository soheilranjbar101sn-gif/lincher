/*
 * OTT Roleplay home banner. GPL-3.0-or-later.
 * Added to an unofficial modified version of Zalith Launcher 2.
 */
package com.movtery.zalithlauncher.ott

import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.ui.Alignment
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.graphics.TileMode
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.res.painterResource
import com.movtery.zalithlauncher.R
import com.movtery.zalithlauncher.game.version.installed.Version
import com.movtery.zalithlauncher.game.version.installed.VersionsManager
import com.movtery.zalithlauncher.game.version.multiplayer.AllServers
import com.movtery.zalithlauncher.game.version.multiplayer.ServerData
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL

private data class Mode(val title: String, val address: String)

private data class Remote(
    val address: String = OttConfig.SERVER_ADDRESS,
    val news: String = "",
    val modes: List<Mode> = emptyList(),
)

private fun get(path: String): String {
    val c = URL(OttConfig.PANEL_URL + path).openConnection() as HttpURLConnection
    c.connectTimeout = 5000
    c.readTimeout = 8000
    return try {
        c.inputStream.bufferedReader().use { it.readText() }
    } finally {
        c.disconnect()
    }
}

/** Game modes (SMP, Prison, ...) are added in the admin panel and appear here without a new APK. */
private fun fetchModes(): List<Mode> = runCatching {
    val list = JSONArray(get("/api/public/sections"))
    (0 until list.length()).map { list.getJSONObject(it) }
        .filter { it.optInt("maintenance") == 0 && ADDRESS.matches(it.optString("address")) }
        .map { Mode("${it.optString("icon")} ${it.optString("name")}", it.optString("address")) }
}.getOrDefault(emptyList())

private val ADDRESS = Regex("[A-Za-z0-9.\\-]{1,100}(:\\d{1,5})?")

/** Server address and announcement come from the admin panel, so they change without a new APK. */
private suspend fun fetchRemote(): Remote = withContext(Dispatchers.IO) {
    if (OttConfig.PANEL_URL.isEmpty()) return@withContext Remote()
    val modes = fetchModes()
    runCatching {
        val json = JSONObject(get("/api/public/config"))
        val address = json.optString("server_address").takeIf { ADDRESS.matches(it) }
        Remote(address ?: OttConfig.SERVER_ADDRESS, json.optString("announcement").take(300), modes)
    }.getOrDefault(Remote(modes = modes))
}

/** Puts OTT in the in-game multiplayer list of this version. */
private suspend fun addToServerList(version: Version, address: String) {
    val dir: File = version.getGameDir().apply { mkdirs() }
    val servers = AllServers()
    servers.loadServers(File(dir, "servers.dat"))
    if (servers.serverList.none { it.originIp.equals(address, ignoreCase = true) }) {
        servers.addServer(ServerData(name = "OTT Roleplay", originIp = address))
        servers.save(dir)
    }
}

@Composable
fun OttHero(
    onPlay: (Version?, String) -> Unit,
    onInstall: () -> Unit,
    onOpenShop: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val versions by VersionsManager.versions.collectAsState()
    val current by VersionsManager.currentVersion.collectAsState()
    val remote by produceState(Remote()) { value = fetchRemote() }
    val scope = rememberCoroutineScope()

    fun Version.isOtt() = isValid() && getVersionInfo()?.minecraftVersion == OttConfig.MC_VERSION
    //the selected version wins (e.g. a Fabric or modpack install), otherwise any 1.21.1
    val target = current?.takeIf { it.isOtt() } ?: versions.firstOrNull { it.isOtt() }

    val motion = rememberInfiniteTransition(label = "ott")
    val phase by motion.animateFloat(
        0f, 1f, infiniteRepeatable(tween(7000, easing = LinearEasing)), label = "phase"
    )
    val pulse by motion.animateFloat(
        1f, 1.05f, infiniteRepeatable(tween(850), RepeatMode.Reverse), label = "pulse"
    )

    Column(
        modifier = modifier
            .fillMaxWidth()
            .padding(horizontal = 12.dp, vertical = 6.dp)
            .clip(RoundedCornerShape(22.dp))
            .drawBehind {
                drawRect(Brush.linearGradient(listOf(Color(0xE62E1065), Color(0xB30B0716), Color(0xE6083344))))
                //a light sweeping across the card
                val x = size.width * (phase * 2.4f - 0.7f)
                drawRect(
                    Brush.linearGradient(
                        listOf(Color.Transparent, Color(0x22FFFFFF), Color.Transparent),
                        Offset(x, 0f), Offset(x + size.width * 0.3f, size.height)
                    )
                )
                //glowing border whose colours travel around it
                val shift = size.width * phase * 2f
                drawRoundRect(
                    Brush.linearGradient(
                        listOf(Color(0xFFA855F7), Color(0xFF22D3EE), Color(0xFFF472B6), Color(0xFFA855F7)),
                        Offset(shift, 0f), Offset(shift + size.width, 0f), TileMode.Repeated
                    ),
                    cornerRadius = CornerRadius(22.dp.toPx()), style = Stroke(4.dp.toPx())
                )
            }
            .padding(12.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp)
    ) {
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Image(
                painterResource(R.drawable.ic_launcher_foreground),
                contentDescription = null,
                modifier = Modifier
                    .size(84.dp)
                    .graphicsLayer {
                        scaleX = 1.3f * pulse
                        scaleY = 1.3f * pulse
                    }
            )
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                Text(
                    "OTT رول پلی",
                    style = MaterialTheme.typography.headlineMedium.copy(
                        brush = Brush.linearGradient(listOf(Color.White, Color(0xFF67E8F9), Color(0xFFE9D5FF)))
                    ),
                    fontWeight = FontWeight.Black
                )
                Text(
                    remote.news.ifEmpty { "دنیای خودت را بساز، نقش خودت را بازی کن" },
                    color = Color.White.copy(alpha = 0.85f), maxLines = 2,
                    style = MaterialTheme.typography.bodySmall
                )
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                    Button(
                        modifier = Modifier
                            .graphicsLayer {
                                scaleX = pulse
                                scaleY = pulse
                            }
                            .background(
                                Brush.horizontalGradient(listOf(Color(0xFF9333EA), Color(0xFFDB2777))),
                                CircleShape
                            ),
                        colors = ButtonDefaults.buttonColors(containerColor = Color.Transparent, contentColor = Color.White),
                        contentPadding = PaddingValues(horizontal = 32.dp),
                        enabled = target == null || remote.address.isNotEmpty(),
                        onClick = {
                            val version = target
                            if (version == null) {
                                onInstall()
                            } else scope.launch {
                                addToServerList(version, remote.address)
                                VersionsManager.saveVersion(version)
                                onPlay(version, remote.address)
                            }
                        }
                    ) {
                        Text(
                            if (target == null) "⬇ نصب ${OttConfig.MC_VERSION}" else "▶ ورود به سرور",
                            fontWeight = FontWeight.Bold
                        )
                    }
                    if (OttConfig.PANEL_URL.isNotEmpty()) {
                        OutlinedButton(onClick = { onOpenShop(OttConfig.PANEL_URL) }) {
                            Text("🛒 فروشگاه و حساب من", color = Color.White)
                        }
                    }
                }
            }
        }
        if (target != null && remote.modes.isNotEmpty()) {
            Row(
                modifier = Modifier.horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                remote.modes.forEach { mode ->
                    OutlinedButton(onClick = {
                        scope.launch {
                            addToServerList(target, mode.address)
                            VersionsManager.saveVersion(target)
                            onPlay(target, mode.address)
                        }
                    }) {
                        Text(mode.title, color = Color.White)
                    }
                }
            }
        }
        //required by the upstream licence (GPL-3.0 section 7 terms)
        Text(
            "نسخهٔ غیررسمی تغییریافته · Unofficial modified version of Zalith Launcher 2",
            color = Color.White.copy(alpha = 0.6f),
            style = MaterialTheme.typography.labelSmall
        )
    }
}
