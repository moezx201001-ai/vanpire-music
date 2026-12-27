/*
 * Metrolist Project (C) 2026
 * Licensed under GPL-3.0 | See git history for contributors
 */

package com.metrolist.shared.ui.components

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance

/**
 * The page backdrop the glass has to smear.
 *
 * Glass over a flat colour is a flat colour, which is exactly what the app looked like: every page
 * sat on one opaque surface, so a blurred backdrop had nothing to blur. This paints a slow wash
 * seeded from the theme - a warm bloom in one corner, a cool one in the other, and a vertical fade
 * that keeps the list area quiet - so panels, chips and the bar have real colour behind them and the
 * blur has structure to work with.
 *
 * It is drawn from the theme rather than the current artwork on purpose: no image load, no async
 * state, no per-track flash, and it works on a cold start with nothing playing.
 */
@Composable
fun AppBackdrop(modifier: Modifier = Modifier) {
    val scheme = MaterialTheme.colorScheme
    val dark = scheme.surface.luminance() < 0.5f
    val surface = scheme.surface
    // Colour strength: enough to read through the glass, never enough to fight the text.
    val warm = scheme.primary.copy(alpha = if (dark) 0.55f else 0.40f)
    val cool = scheme.tertiary.copy(alpha = if (dark) 0.40f else 0.30f)
    Box(
        modifier
            .fillMaxSize()
            .background(surface)
            .drawWithCache {
                val topBloom =
                    Brush.radialGradient(
                        colors = listOf(warm, Color.Transparent),
                        center = Offset(size.width * 0.15f, -size.height * 0.05f),
                        radius = size.maxDimension * 0.85f,
                    )
                val bottomBloom =
                    Brush.radialGradient(
                        colors = listOf(cool, Color.Transparent),
                        center = Offset(size.width * 1.05f, size.height * 0.75f),
                        radius = size.maxDimension * 0.75f,
                    )
                val settle =
                    Brush.verticalGradient(
                        0f to Color.Transparent,
                        0.45f to Color.Transparent,
                        1f to surface.copy(alpha = 0.70f),
                    )
                onDrawBehind {
                    drawRect(brush = topBloom)
                    drawRect(brush = bottomBloom)
                    drawRect(brush = settle)
                }
            },
    )
}
