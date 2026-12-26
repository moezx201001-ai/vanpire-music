/*
 * Metrolist Project (C) 2026
 * Licensed under GPL-3.0 | See git history for contributors
 */

package com.metrolist.shared.ui.components

import androidx.compose.runtime.Composable
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.composed
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.foundation.layout.Box
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.BlurEffect
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.layer.GraphicsLayer
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.TileMode
import androidx.compose.ui.graphics.addOutline
import androidx.compose.ui.graphics.drawOutline
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipPath
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.graphics.layer.drawLayer
import androidx.compose.ui.graphics.rememberGraphicsLayer
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.positionInWindow
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.dp
import com.metrolist.shared.ui.utils.supportsNativeBlur

/**
 * Backdrop capture for the glass surfaces.
 *
 * Compose cannot blur what sits behind a composable, so the screen content records itself into a
 * graphics layer, a second layer holds a blurred copy of it, and every glass surface samples the
 * region under itself out of that blurred copy. This is the mechanism an iOS-style dock uses: the
 * content behind the glass is genuinely smeared, with its shapes and colours still readable.
 *
 * The content itself is drawn sharp from the first layer and only the surfaces read the blurred one,
 * so the page never looks blurred. Where the platform has no blur support the surfaces fall back to
 * their tinted fill, which is why the fallback colour is a parameter of every surface.
 */
object LiquidGlassBackdrop {
    var sharp: GraphicsLayer? = null
    var blurred: GraphicsLayer? = null
    var contentOrigin: Offset = Offset.Zero
    var blurRadiusPx: Float = 0f
    /** When true the host stops re-recording, so a full-screen surface cannot sample itself. */
    var frozen: Boolean = false
    /** Time of the last capture; the backdrop is refreshed on an idle cadence rather than every frame. */
    var lastCaptureNs: Long = 0L
    /** Glass surfaces currently on screen; when this is zero the host does not capture at all. */
    var activeSurfaces: Int = 0
    /** One full-screen copy per frame is what makes lists stutter, so refresh on this cadence instead. */
    const val CAPTURE_INTERVAL_NS: Long = 100_000_000L
}

/**
 * Put this on the content that should be visible through the glass. It records the content into the
 * shared layers; the glass surfaces draw their slice of the blurred copy on top.
 */
fun Modifier.liquidGlassSource(): Modifier =
    composed {
        val sharp = rememberGraphicsLayer()
        val blurred = rememberGraphicsLayer()
        SideEffect {
            LiquidGlassBackdrop.sharp = sharp
            LiquidGlassBackdrop.blurred = blurred
        }
        this.onGloballyPositioned { LiquidGlassBackdrop.contentOrigin = it.positionInWindow() }
            .drawWithCache {
                onDrawWithContent {
                    val now = System.nanoTime()
                    val due = now - LiquidGlassBackdrop.lastCaptureNs >= LiquidGlassBackdrop.CAPTURE_INTERVAL_NS
                    val idle = LiquidGlassBackdrop.activeSurfaces <= 0
                    if ((LiquidGlassBackdrop.frozen || idle || !due) && LiquidGlassBackdrop.blurred != null) {
                        // Reuse the last capture; the glass backdrop does not need every frame.
                        drawLayer(sharp)
                        return@onDrawWithContent
                    }
                    LiquidGlassBackdrop.lastCaptureNs = now
                    sharp.record { this@onDrawWithContent.drawContent() }
                    drawLayer(sharp)
                    val radius = LiquidGlassBackdrop.blurRadiusPx
                    if (radius > 0.5f) {
                        blurred.renderEffect = BlurEffect(radius, radius, TileMode.Clamp)
                        blurred.record { drawLayer(sharp) }
                    }
                }
            }
    }

/**
 * Draws the glass: the blurred content behind this surface, clipped to [shape], then the translucent
 * fill, the gloss wash, a 2dp bright border, an inner shadow along the bottom and the specular line.
 *
 * [fallback] is the colour used when no backdrop is available (older platforms, or a surface outside
 * the recorded content), so the surface degrades to the tinted version instead of going grey.
 */
fun Modifier.liquidGlassSurface(
    shape: Shape,
    style: LiquidGlassStyle,
    fallback: Color,
    shadow: Boolean = true,
): Modifier =
    composed {
        val density = LocalDensity.current
        val blurPx = with(density) { style.blurRadius.toPx() }
        androidx.compose.runtime.DisposableEffect(Unit) {
            LiquidGlassBackdrop.activeSurfaces += 1
            onDispose { LiquidGlassBackdrop.activeSurfaces = (LiquidGlassBackdrop.activeSurfaces - 1).coerceAtLeast(0) }
        }
        var position by remember { mutableStateOf(Offset.Zero) }

        // Colourless glass: a neutral wash over the captured backdrop, the artwork supplies the colour.
        val glassTint = style.neutralFill
        val fillTop = glassTint.copy(alpha = (style.fillAlpha * 0.90f).coerceIn(0f, 1f))
        val fillBottom = glassTint.copy(alpha = (style.fillAlpha * 1.05f).coerceIn(0f, 1f))
        val glossTop = Color.White.copy(alpha = (style.highlightAlpha * 0.55f).coerceIn(0f, 1f))
        val glossMid = Color.White.copy(alpha = (style.highlightAlpha * 0.10f).coerceIn(0f, 1f))
        val borderTop = Color.White.copy(alpha = (0.30f + 0.50f * style.highlightAlpha).coerceIn(0f, 0.95f))
        val borderMid = Color.White.copy(alpha = (0.08f + 0.22f * style.rimAlpha).coerceIn(0f, 0.5f))
        val specular = Color.White.copy(alpha = (0.50f + 0.45f * style.highlightAlpha).coerceIn(0f, 1f))
        val innerShadow = Color.Black.copy(alpha = 0.12f)
        val elevation = style.shadowElevation

        SideEffect { LiquidGlassBackdrop.blurRadiusPx = blurPx }

        this.onGloballyPositioned { position = it.positionInWindow() }
            .then(if (shadow) Modifier.shadow(elevation, shape, clip = false) else Modifier)
            .clip(shape)
            .drawWithCache {
                val outline = shape.createOutline(size, layoutDirection, this)
                val path = Path().apply { addOutline(outline) }
                val fill = Brush.verticalGradient(0f to fillTop, 1f to fillBottom)
                val gloss = Brush.verticalGradient(0f to glossTop, 0.45f to glossMid, 0.8f to Color.Transparent)
                val border = Brush.verticalGradient(0f to borderTop, 0.55f to borderMid, 1f to borderTop)
                val shadowWash = Brush.verticalGradient(0.80f to Color.Transparent, 1f to innerShadow)
                val originX = LiquidGlassBackdrop.contentOrigin.x
                val originY = LiquidGlassBackdrop.contentOrigin.y
                val sampleX = position.x
                val sampleY = position.y
                onDrawBehind {
                    val backdrop = LiquidGlassBackdrop.blurred
                    if (backdrop != null && blurPx > 0.5f && supportsNativeBlur()) {
                        clipPath(path) {
                            translate(left = originX - sampleX, top = originY - sampleY) {
                                drawLayer(backdrop)
                            }
                        }
                    }
                    drawOutline(outline, fill)
                    drawOutline(outline, gloss)
                    drawOutline(outline, border, style = Stroke(width = 2.dp.toPx()))
                    drawRect(brush = shadowWash)
                    drawRect(
                        color = specular,
                        topLeft = Offset(size.width * 0.12f, 1.5.dp.toPx()),
                        size = Size(size.width * 0.76f, 1.4.dp.toPx()),
                    )
                }
            }
    }

/**
 * Draws a blurred copy of the page inside [shape], from the layer the page recorded for us.
 *
 * The blur is a renderEffect on this composable's own graphics layer, which is the mechanism the
 * rest of the app already uses for blur, rather than a property of the recorded layer. Put this
 * behind a surface's content and lower the surface's fill to see the page through it.
 */
@Composable
fun LiquidGlassBackdropCopy(
    shape: Shape,
    blurRadiusPx: Float,
    modifier: Modifier = Modifier,
) {
    if (!supportsNativeBlur() || blurRadiusPx <= 0.5f) return
    var position by remember { mutableStateOf(Offset.Zero) }
    Box(
        modifier
            .onGloballyPositioned { position = it.positionInWindow() }
            .clip(shape)
            .graphicsLayer {
                renderEffect = BlurEffect(blurRadiusPx, blurRadiusPx, TileMode.Clamp)
            }.drawWithContent {
                val source = LiquidGlassBackdrop.sharp ?: return@drawWithContent
                val origin = LiquidGlassBackdrop.contentOrigin
                translate(left = origin.x - position.x, top = origin.y - position.y) {
                    drawLayer(source)
                }
            },
    )
}
