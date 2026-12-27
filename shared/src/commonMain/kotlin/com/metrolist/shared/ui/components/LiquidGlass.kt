/*
 * Metrolist Project (C) 2026
 * Licensed under GPL-3.0 | See git history for contributors
 */

package com.metrolist.shared.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.Immutable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.drawOutline
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.metrolist.shared.settings.Settings
import com.metrolist.shared.ui.utils.supportsNativeBlur

/**
 * Resolved Liquid Glass parameters.
 *
 * The two settings sliders drive the rendering directly:
 *  - strength sets how hard the panel blurs what sits behind it (up to ~38dp, genuinely heavy),
 *  - transparency sets how much of that backdrop shows through the fill and how bright the
 *    specular edge is, so the two ends of each slider look plainly different.
 */
@Immutable
data class LiquidGlassStyle(
    val enabled: Boolean,
    val blurRadius: Dp,
    val neutralFill: Color,
    val blurScale: Float,
    val fillAlpha: Float,
    /** Opaque frost for a surface over a text list: the text behind it disappears instead of ghosting. */
    val pillFrostAlpha: Float,
    /** Thin glass for a surface over the blurred artwork: the artwork supplies the structure. */
    val sheetGlassAlpha: Float,
    val surfaceAlpha: Float,
    val borderAlpha: Float,
    val highlightAlpha: Float,
    val rimAlpha: Float,
    val shadowElevation: Dp,
) {
    /** Applies the transparency to a surface colour without dropping it below a readable floor. */
    fun tint(base: Color): Color = base.copy(alpha = (base.alpha * surfaceAlpha).coerceIn(0f, 1f))
}

@Composable
fun rememberLiquidGlassStyle(): LiquidGlassStyle {
    val settings = Settings.shared
    val transparency = (settings.glassTransparency / 100f).coerceIn(0f, 1f)
    val strength = (settings.glassStrength / 100f).coerceIn(0f, 1f)
    val nativeBlur = supportsNativeBlur()

    // Strength is the blur radius itself: a mild frost at the bottom of the range, a heavy smear at the top.
    val blurRadius = (4f + 60f * strength).dp
    // iOS glass is colourless: the colour comes from the backdrop, never from the surface itself.
    val dark = MaterialTheme.colorScheme.surface.luminance() < 0.5f
    val neutralFill = if (dark) Color.Black else Color.White

    // Transparency is the fill: milky at the bottom of the range, nearly clear glass at the top, so the
    // artwork reads straight through it. Without a real blur behind it a panel has to carry its own
    // contrast, so the floor stays high on those devices.
    val minAlpha = if (nativeBlur) 0.05f else 0.55f
    // Frosted, not see-through: the heavier the blur, the more the fill carries, so text behind the
    // surface stops being legible instead of ghosting through.
    val frostFloor = 0.22f + 0.42f * strength
    val fillAlpha = maxOf((0.74f - 0.68f * transparency).coerceIn(minAlpha, 0.78f), frostFloor)

    return LiquidGlassStyle(
        enabled = true,
        blurRadius = blurRadius,
        neutralFill = neutralFill,
        // The artwork backdrop scales with strength: 0.12x is a light frost, 1.7x is a heavy smear.
        blurScale = 0.12f + 1.58f * strength,
        fillAlpha = fillAlpha,
        pillFrostAlpha = 1f,
        // The sheet is nearly clear glass: the border and the specular arc show its edge, not the fill.
        sheetGlassAlpha = (0.10f + 0.10f * strength).coerceIn(0.10f, 0.20f),
        surfaceAlpha = fillAlpha,
        borderAlpha = 0.10f + 0.30f * strength,
        // Thin glass shows its specular edge much more, thick glass shows a stronger rim.
        highlightAlpha = (0.12f + 0.70f * transparency).coerceIn(0f, 0.9f),
        // At high transparency the rim is the only thing separating the glass from the artwork, so
        // it keeps a visible floor instead of fading out with the fill.
        rimAlpha = (0.20f + 0.40f * strength).coerceIn(0.18f, 0.60f),
        shadowElevation = (2f + 10f * strength).dp,
    )
}

@Composable
fun LiquidGlassStyle.panelBorder(): BorderStroke =
    BorderStroke(1.dp, Color.White.copy(alpha = borderAlpha))

/**
 * Paints a glossy glass panel over whatever sits behind it: a translucent fill, a vertical gloss
 * wash, a bright specular line along the top edge, a soft inner highlight and a rim light.
 *
 * The blur of the backdrop is done by the caller (the artwork background uses [LiquidGlassStyle.blurRadius]),
 * because Compose has no portable backdrop capture; this modifier supplies the wet-glass surface.
 */
fun Modifier.liquidGlassPanel(
    shape: Shape,
    style: LiquidGlassStyle,
    base: Color,
    shadow: Boolean = true,
): Modifier {
    val fillTop = base.copy(alpha = (style.fillAlpha * 0.86f).coerceIn(0f, 1f))
    val fillMiddle = base.copy(alpha = style.fillAlpha.coerceIn(0f, 1f))
    val fillBottom = base.copy(alpha = (style.fillAlpha * 1.08f).coerceIn(0f, 1f))
    val glossTop = Color.White.copy(alpha = (style.highlightAlpha * 0.55f).coerceIn(0f, 1f))
    val glossMid = Color.White.copy(alpha = (style.highlightAlpha * 0.10f).coerceIn(0f, 1f))
    val rimTop = Color.White.copy(alpha = style.rimAlpha.coerceIn(0f, 1f))
    val rimMid = Color.White.copy(alpha = (style.rimAlpha * 0.22f).coerceIn(0f, 1f))
    val rimBottom = Color.White.copy(alpha = (style.rimAlpha * 0.55f).coerceIn(0f, 1f))
    val specularMid = Color.White.copy(alpha = style.highlightAlpha.coerceIn(0f, 1f))
    val specularSide = Color.White.copy(alpha = (style.highlightAlpha * 0.75f).coerceIn(0f, 1f))
    val elevation = style.shadowElevation
    return this
        .then(if (shadow) Modifier.shadow(elevation, shape, clip = false) else Modifier)
        .clip(shape)
        .drawWithCache {
            val outline = shape.createOutline(size, layoutDirection, this)
            val fill = Brush.verticalGradient(0f to fillTop, 0.55f to fillMiddle, 1f to fillBottom)
            val gloss = Brush.verticalGradient(0f to glossTop, 0.30f to glossMid, 0.62f to Color.Transparent)
            val rim = Brush.verticalGradient(0f to rimTop, 0.45f to rimMid, 1f to rimBottom)
            val specular =
                Brush.horizontalGradient(
                    0f to Color.Transparent,
                    0.18f to specularSide,
                    0.5f to specularMid,
                    0.82f to specularSide,
                    1f to Color.Transparent,
                )
            val specularY = 1.dp.toPx()
            val specularWidth = 1.2.dp.toPx()
            val innerStroke = Stroke(width = 3.dp.toPx())
            val edgeStroke = Stroke(width = 1.dp.toPx())
            onDrawBehind {
                drawOutline(outline, fill)
                drawOutline(outline, gloss)
                drawOutline(outline, rim, style = innerStroke)
                drawOutline(outline, rim, style = edgeStroke)
                drawRect(
                    brush = specular,
                    topLeft = Offset(size.width * 0.06f, specularY),
                    size = Size(size.width * 0.88f, specularWidth),
                )
            }
        }
}

/**
 * Draws only the wet-glass highlights on top of existing content: the top specular line, a soft inner
 * highlight and the rim light. Used on controls that already paint their own container colour.
 */
fun Modifier.liquidGlassGloss(
    shape: Shape,
    style: LiquidGlassStyle,
): Modifier {
    val glossTop = Color.White.copy(alpha = (style.highlightAlpha * 0.45f).coerceIn(0f, 1f))
    val glossMid = Color.White.copy(alpha = (style.highlightAlpha * 0.08f).coerceIn(0f, 1f))
    val rimTop = Color.White.copy(alpha = style.rimAlpha.coerceIn(0f, 1f))
    val rimMid = Color.White.copy(alpha = (style.rimAlpha * 0.18f).coerceIn(0f, 1f))
    val rimBottom = Color.White.copy(alpha = (style.rimAlpha * 0.50f).coerceIn(0f, 1f))
    val specularMid = Color.White.copy(alpha = (style.highlightAlpha * 0.90f).coerceIn(0f, 1f))
    val specularSide = Color.White.copy(alpha = (style.highlightAlpha * 0.70f).coerceIn(0f, 1f))
    return this.clip(shape).drawWithCache {
        val outline = shape.createOutline(size, layoutDirection, this)
        val gloss = Brush.verticalGradient(0f to glossTop, 0.35f to glossMid, 0.65f to Color.Transparent)
        val rim = Brush.verticalGradient(0f to rimTop, 0.45f to rimMid, 1f to rimBottom)
        val specular =
            Brush.horizontalGradient(
                0f to Color.Transparent,
                0.2f to specularSide,
                0.5f to specularMid,
                0.8f to specularSide,
                1f to Color.Transparent,
            )
        val edgeStroke = Stroke(width = 1.dp.toPx())
        val specularY = 1.dp.toPx()
        val specularWidth = 1.2.dp.toPx()
        onDrawWithContent {
            drawContent()
            drawOutline(outline, gloss)
            drawOutline(outline, rim, style = edgeStroke)
            drawRect(
                brush = specular,
                topLeft = Offset(size.width * 0.10f, specularY),
                size = Size(size.width * 0.80f, specularWidth),
            )
        }
    }
}

/** A glossy circle, used for transport controls and the nav bar's search button. */
fun Modifier.liquidGlassCircle(
    style: LiquidGlassStyle,
    base: Color,
    shadow: Boolean = true,
): Modifier = liquidGlassPanel(CircleShape, style, base, shadow)

/**
 * A small live preview of the glass: a photo-like backdrop with a floating dock over it, drawn with
 * the same fill, gloss, specular edge and rim the real panels use, so both sliders show immediately.
 */
@Composable
fun LiquidGlassPreview(
    modifier: Modifier = Modifier,
    style: LiquidGlassStyle = rememberLiquidGlassStyle(),
) {
    val outer = RoundedCornerShape(20.dp)
    val backdrop =
        Brush.linearGradient(
            listOf(Color(0xFF6D5BF5), Color(0xFFD94FA6), Color(0xFF23B39B)),
        )
    val surface = MaterialTheme.colorScheme.surface
    Box(
        modifier =
            modifier
                .fillMaxWidth()
                .height(118.dp)
                .padding(horizontal = 16.dp, vertical = 8.dp)
                .clip(outer)
                .background(backdrop),
        contentAlignment = Alignment.Center,
    ) {
        Row(
            modifier =
                Modifier
                    .fillMaxWidth(0.88f)
                    .height(60.dp)
                    .liquidGlassPanel(CircleShape, style, surface),
            horizontalArrangement = Arrangement.Center,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = "vanpire",
                color = MaterialTheme.colorScheme.onSurface,
                style = MaterialTheme.typography.titleMedium,
            )
        }
    }
}

/**
 * The cheap half of glass for surfaces that sit inside the captured page: a soft diagonal highlight
 * across the top-left corner and a hairline rim. No blur, no capture, so it costs one gradient draw
 * and works over the translucent fills the theme already provides.
 */
fun Modifier.glassCard(shape: Shape): Modifier =
    this
        .clip(shape)
        .drawWithCache {
            val outline = shape.createOutline(size, layoutDirection, this)
            val specular =
                Brush.linearGradient(
                    0f to Color.White.copy(alpha = 0.34f),
                    0.45f to Color.White.copy(alpha = 0.10f),
                    1f to Color.Transparent,
                    start = Offset.Zero,
                    end = Offset(size.width * 0.85f, size.height * 1.1f),
                )
            val rim = Color.White.copy(alpha = 0.22f)
            onDrawWithContent {
                drawContent()
                drawOutline(outline, specular)
                drawOutline(outline, rim, style = Stroke(width = 1.dp.toPx()))
            }
        }
