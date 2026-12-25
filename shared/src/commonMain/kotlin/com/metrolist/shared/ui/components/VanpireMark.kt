/*
 * Metrolist Project (C) 2026
 * Licensed under GPL-3.0 | See git history for contributors
 */

package com.metrolist.shared.ui.components

import androidx.compose.ui.graphics.Color

/**
 * Temporary diagnostic build: every candidate layer that could paint the mini player pill or the
 * player sheet is given its own flat colour, so a screenshot names the layer that actually paints.
 *
 * Not part of the shipped design. Set [LAYERS] to false to get the normal rendering back.
 */
object VanpireMark {
    const val LAYERS: Boolean = false

    /** Magenta: the sheet's own fill, which paints both the collapsed pill and the expanded sheet. */
    val SHEET_FILL: Color = Color(0xFFFF00FF)

    /** Cyan: the player screen's root background box, inside the sheet content. */
    val PLAYER_ROOT: Color = Color(0xFF00FFFF)

    /** Lime: the album palette wash box in the player screen. */
    val PLAYER_WASH: Color = Color(0xFF00FF00)

    /** Yellow: the sheet's `background` scrim slot, drawn behind the sheet. */
    val SHEET_BG: Color = Color(0xFFFFFF00)

    /** Blue: the pill surface's own container colour. */
    val MINI_SURFACE: Color = Color(0xFF0000FF)
}
