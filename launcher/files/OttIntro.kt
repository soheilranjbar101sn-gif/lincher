/* OTT Roleplay start animation. GPL-3.0-or-later. */
package com.movtery.zalithlauncher.ott

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.movtery.zalithlauncher.R
import kotlin.math.cos
import kotlin.math.sin

/** Once per app process, not on every rotation or return to the home screen. */
private var introShown = false

@Composable
fun OttIntro(modifier: Modifier = Modifier) {
    var visible by remember { mutableStateOf(!introShown) }
    if (!visible) return
    val time = remember { Animatable(0f) }
    LaunchedEffect(Unit) {
        time.animateTo(1f, tween(2800, easing = LinearEasing))
        introShown = true
        visible = false
    }
    val t = time.value
    fun stage(from: Float, to: Float) = FastOutSlowInEasing.transform(((t - from) / (to - from)).coerceIn(0f, 1f))
    val logo = stage(0.12f, 0.45f)
    val title = stage(0.42f, 0.65f)

    Box(
        modifier = modifier
            .graphicsLayer { alpha = 1f - stage(0.88f, 1f) }
            .background(Color(0xFF07040F))
            .clickable {
                introShown = true
                visible = false
            }
            .drawBehind {
                val middle = Offset(size.width / 2, size.height / 2 - 30.dp.toPx())
                drawCircle(
                    Brush.radialGradient(listOf(Color(0x807C3AED), Color.Transparent), middle, size.minDimension * 0.6f),
                    radius = size.minDimension * 0.6f, center = middle
                )
                //blocks fly in from outside and orbit the logo
                val gather = stage(0f, 0.5f)
                repeat(28) { i ->
                    val angle = i * 0.2244f + t * 2.5f
                    val radius = (90 + i % 4 * 18).dp.toPx() + (1f - gather) * size.maxDimension * 0.6f
                    val side = (5 + i % 3 * 3).dp.toPx()
                    drawRect(
                        listOf(Color(0xFFA855F7), Color(0xFF22D3EE), Color(0xFFF472B6))[i % 3].copy(alpha = 0.8f * gather),
                        topLeft = middle + Offset(cos(angle) * radius, sin(angle) * radius * 0.55f),
                        size = Size(side, side)
                    )
                }
                //shock wave when the logo lands
                val wave = stage(0.4f, 0.75f)
                if (wave > 0f && wave < 1f) {
                    drawCircle(
                        Color(0xFF22D3EE).copy(alpha = 1f - wave), radius = 60.dp.toPx() + wave * size.minDimension * 0.5f,
                        center = middle, style = Stroke(3.dp.toPx())
                    )
                }
            },
        contentAlignment = Alignment.Center
    ) {
        Column(horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center) {
            Image(
                painterResource(R.drawable.ic_launcher_foreground),
                contentDescription = null,
                modifier = Modifier
                    .size(180.dp)
                    .graphicsLayer {
                        alpha = logo
                        scaleX = 2.2f - 1.2f * logo
                        scaleY = 2.2f - 1.2f * logo
                        rotationY = (1f - logo) * 180f
                    }
            )
            Text(
                "OTT رول پلی", color = Color.White, fontSize = 30.sp, fontWeight = FontWeight.Black,
                modifier = Modifier.graphicsLayer {
                    alpha = title
                    translationY = (1f - title) * 40.dp.toPx()
                }
            )
        }
    }
}
