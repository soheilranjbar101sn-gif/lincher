/* OTT Roleplay animated night-world background. GPL-3.0-or-later. */
package com.movtery.zalithlauncher.ott

import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.DrawScope
import kotlin.math.PI
import kotlin.math.floor
import kotlin.math.sin

private const val TAU = (2 * PI).toFloat()

/** An isometric block: three faces in different light. */
private fun DrawScope.cube(x: Float, y: Float, r: Float, color: Color) {
    fun face(shade: Float, vararg p: Float) {
        val path = Path().apply {
            moveTo(x + p[0] * r, y + p[1] * r)
            for (i in 2 until p.size step 2) lineTo(x + p[i] * r, y + p[i + 1] * r)
            close()
        }
        drawPath(path, Color(color.red * shade, color.green * shade, color.blue * shade, color.alpha))
    }
    face(1f, 0f, -1f, 0.87f, -0.5f, 0f, 0f, -0.87f, -0.5f)
    face(0.7f, -0.87f, -0.5f, 0f, 0f, 0f, 1f, -0.87f, 0.5f)
    face(0.45f, 0.87f, -0.5f, 0.87f, 0.5f, 0f, 1f, 0f, 0f)
}

/** Blocky mountain range that scrolls; its shape repeats every 24 columns. */
private fun DrawScope.hills(shift: Float, base: Float, height: Float, seed: Float, color: Color) {
    val w = size.width / 20f
    val start = floor(shift).toInt()
    for (i in 0..21) {
        val a = (start + i) % 24 * TAU / 24f
        val level = 0.55f + 0.3f * sin(a * 2 + seed) + 0.15f * sin(a * 5 + seed * 3)
        val step = floor(level * 8) / 8f * height
        drawRect(color, Offset((i - (shift - start)) * w, base - step), Size(w + 1f, size.height - base + step))
    }
}

@Composable
fun OttBackground(modifier: Modifier = Modifier) {
    val motion = rememberInfiniteTransition(label = "ottBackground")
    //one long loop; every speed below is a whole number of cycles so it never jumps
    val time by motion.animateFloat(
        0f, 1f, infiniteRepeatable(tween(96_000, easing = LinearEasing)), label = "time"
    )
    Canvas(modifier) {
        val w = size.width
        val h = size.height
        val d = size.minDimension
        drawRect(Brush.verticalGradient(listOf(Color(0xFF05030D), Color(0xFF170A33), Color(0xFF3B1366))))

        //aurora
        listOf(Color(0xFF7C3AED), Color(0xFF06B6D4), Color(0xFFDB2777)).forEachIndexed { i, color ->
            val c = Offset(w * (0.2f + 0.3f * i + 0.12f * sin(TAU * (time * (3 + i)) + i * 2)),
                h * (0.3f + 0.12f * sin(TAU * (time * (4 + i)) + i)))
            drawCircle(Brush.radialGradient(listOf(color.copy(alpha = 0.34f), Color.Transparent), c, d * 0.75f), d * 0.75f, c)
        }

        //stars
        repeat(70) { i ->
            val twinkle = 0.5f + 0.5f * sin(TAU * (time * (20 + i % 17)) + i)
            drawCircle(Color.White.copy(alpha = 0.15f + 0.7f * twinkle), d * (0.002f + i % 3 * 0.0012f),
                Offset(w * ((i * 0.618034f) % 1f), h * 0.65f * ((i * 0.381966f * 3f) % 1f)))
        }

        //shooting star
        val shot = (time * 16) % 1f
        if (shot < 0.12f) {
            val k = shot / 0.12f
            val head = Offset(w * (0.9f - 0.6f * k), h * (0.05f + 0.35f * k))
            drawLine(Brush.linearGradient(listOf(Color.White.copy(alpha = 1f - k), Color.Transparent),
                head, head + Offset(w * 0.12f, -h * 0.07f)), head, head + Offset(w * 0.12f, -h * 0.07f), d * 0.006f)
        }

        //moon
        val moon = Offset(w * 0.82f, h * 0.2f)
        drawCircle(Brush.radialGradient(listOf(Color(0x66E9D5FF), Color.Transparent), moon, d * 0.22f), d * 0.22f, moon)
        drawRect(Color(0xFFF3E8FF), moon - Offset(d * 0.055f, d * 0.055f), Size(d * 0.11f, d * 0.11f))
        drawRect(Color(0x33581C87), moon - Offset(d * 0.02f, d * 0.035f), Size(d * 0.035f, d * 0.035f))

        //floating blocks
        repeat(11) { i ->
            val t = (time * (4 + i % 4) + i * 0.173f) % 1f
            val x = w * ((i * 0.618034f + 0.07f) % 1f) + d * 0.04f * sin(TAU * t * 2 + i)
            val alpha = sin(t * PI.toFloat()) * 0.75f
            cube(x, h * (1f - t), d * (0.022f + i % 4 * 0.009f),
                listOf(Color(0xFFA78BFA), Color(0xFF22D3EE), Color(0xFFF472B6), Color(0xFF4ADE80))[i % 4].copy(alpha = alpha))
        }

        hills(time * 48f, h * 0.93f, h * 0.24f, 1f, Color(0xFF241047))
        hills(time * 96f, h * 1.0f, h * 0.18f, 4f, Color(0xFF0E0722))
    }
}
