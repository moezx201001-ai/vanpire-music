/*
 * Metrolist Project (C) 2026
 * Licensed under GPL-3.0 | See git history for contributors
 */

package com.metrolist.shared.ui.components.lyrics

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.metrolist.shared.model.LyricsEntry

/**
 * The lyrics as a plain list, next to the synced scrolling view.
 *
 * The synced view is built around the current line; this one is built around reading: every line the
 * same size, the one playing marked by weight and a tint, the rest quiet. Tapping a line seeks to it
 * when the lyrics carry timing, and the list follows playback unless the reader has scrolled away.
 */
@Composable
fun LyricsListView(
    lyrics: List<LyricsEntry>,
    currentPosition: Long,
    onSeek: (Long) -> Unit,
    textColor: Color,
    modifier: Modifier = Modifier,
    textSizeSp: Float = 18f,
    isSynced: Boolean = true,
    autoScroll: Boolean = true,
    noLyricsText: String = "",
) {
    if (lyrics.isEmpty()) {
        Column(Modifier.fillMaxSize().padding(24.dp)) {
            Text(noLyricsText, color = textColor.copy(alpha = 0.6f), style = MaterialTheme.typography.bodyLarge)
        }
        return
    }

    val listState = rememberLazyListState()
    val activeIndex by remember(lyrics, currentPosition, isSynced) {
        derivedStateOf {
            if (!isSynced) {
                -1
            } else {
                lyrics.indexOfLast { it.time <= currentPosition && !it.isBackground }.coerceAtLeast(0)
            }
        }
    }

    // Follow playback only while the reader has not scrolled the list themselves.
    val readerScrolled by remember { derivedStateOf { listState.isScrollInProgress } }
    LaunchedEffect(activeIndex, autoScroll) {
        if (autoScroll && activeIndex >= 0 && !readerScrolled) {
            listState.animateScrollToItem(activeIndex.coerceIn(0, (lyrics.size - 1).coerceAtLeast(0)))
        }
    }

    LazyColumn(
        modifier = modifier.fillMaxSize(),
        state = listState,
        contentPadding = PaddingValues(horizontal = 20.dp, vertical = 32.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        itemsIndexed(lyrics, key = { index, _ -> index }) { index, entry ->
            if (entry.isBackground) return@itemsIndexed
            val active = index == activeIndex
            val line = entry.text.ifBlank { " " }
            Column(
                Modifier
                    .fillMaxWidth()
                    .then(
                        if (active) {
                            Modifier.background(
                                color = textColor.copy(alpha = 0.08f),
                                shape = RoundedCornerShape(12.dp),
                            )
                        } else {
                            Modifier
                        },
                    )
                    .then(if (isSynced) Modifier.clickable { onSeek(entry.time) } else Modifier)
                    .padding(horizontal = 12.dp, vertical = 10.dp),
            ) {
                Text(
                    text = line,
                    color = if (active) textColor else textColor.copy(alpha = 0.62f),
                    fontSize = textSizeSp.sp,
                    fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal,
                )
                entry.translatedText?.takeIf { it.isNotBlank() }?.let { translation ->
                    Text(
                        text = translation,
                        color = textColor.copy(alpha = if (active) 0.75f else 0.45f),
                        fontSize = (textSizeSp * 0.8f).sp,
                    )
                }
            }
        }
    }
}
