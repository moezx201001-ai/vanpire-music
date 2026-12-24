/*
 * Metrolist Project (C) 2026
 * Licensed under GPL-3.0 | See git history for contributors
 */

package com.metrolist.shared.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.Immutable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import com.metrolist.shared.settings.Settings
import com.metrolist.shared.ui.utils.supportsNativeBlur

/**
 * Resolved Liquid Glass parameters.
 *
 * Transparency and strength come from two settings sliders and drive the rendering directly:
 * transparency sets how much of what sits behind a panel shows through it, strength sets how hard
 * the panel blurs and how bright its edge highlight is.
 */
@Immutable
data class LiquidGlassStyle(
    val enabled: Boolean,
    val surfaceAlpha: Float,
    val blurScale: Float,
    val borderAlpha: Float,
) {
    /** Applies the transparency to a surface colour without dropping it below a readable floor. */
    fun tint(base: Color): Color = base.copy(alpha = (base.alpha * surfaceAlpha).coerceIn(0f, 1f))
}

@Composable
fun rememberLiquidGlassStyle(): LiquidGlassStyle {
    val settings = Settings.shared
    val transparency = (settings.glassTransparency / 100f).coerceIn(0f, 1f)
    val strength = (settings.glassStrength / 100f).coerceIn(0f, 1f)

    // A panel without a real blur behind it has to carry its own contrast, so on devices that
    // cannot blur we never let it fall below a nearly opaque floor.
    val minAlpha = if (supportsNativeBlur()) 0.30f else 0.86f
    val surfaceAlpha = (1f - transparency * 0.70f).coerceIn(minAlpha, 1f)

    return LiquidGlassStyle(
        enabled = transparency > 0.01f,
        surfaceAlpha = surfaceAlpha,
        blurScale = 0.35f + 1.15f * strength,
        borderAlpha = 0.08f + 0.22f * strength,
    )
}

@Composable
fun LiquidGlassStyle.panelBorder(): BorderStroke =
    BorderStroke(1.dp, MaterialTheme.colorScheme.onSurface.copy(alpha = borderAlpha))

/**
 * A small live preview of the glass: a sample backdrop with a panel floating over it, drawn with the
 * same tint and edge highlight the real panels use, so the two sliders show their effect immediately.
 */
@Composable
fun LiquidGlassPreview(
    modifier: Modifier = Modifier,
    style: LiquidGlassStyle = rememberLiquidGlassStyle(),
) {
    val shape = RoundedCornerShape(20.dp)
    val backdrop =
        Brush.linearGradient(
            listOf(Color(0xFF6D5BF5), Color(0xFFD94FA6), Color(0xFF23B39B)),
        )
    Box(
        modifier =
            modifier
                .fillMaxWidth()
                .height(104.dp)
                .padding(horizontal = 16.dp, vertical = 8.dp)
                .clip(shape)
                .background(backdrop),
        contentAlignment = Alignment.Center,
    ) {
        Box(
            modifier =
                Modifier
                    .fillMaxWidth(0.72f)
                    .height(56.dp)
                    .clip(RoundedCornerShape(16.dp))
                    .background(style.tint(MaterialTheme.colorScheme.surface), RoundedCornerShape(16.dp))
                    .border(style.panelBorder(), RoundedCornerShape(16.dp)),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                text = "vanpire",
                color = MaterialTheme.colorScheme.onSurface,
                style = MaterialTheme.typography.titleMedium,
            )
        }
    }
}
