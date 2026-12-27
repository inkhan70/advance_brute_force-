package com.example.ui.screens

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.minimumInteractiveComponentSize
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.example.R
import com.example.model.BreathPattern
import com.example.model.BreathPhase
import com.example.model.BreathUiState
import com.example.model.DefaultBreathPatterns
import com.example.ui.components.BreathOrbCanvas
import com.example.ui.components.TimerControlRow
import kotlin.math.ceil

@Composable
fun BreathScreen(
  state: BreathUiState,
  onSelectPattern: (BreathPattern) -> Unit,
  onToggle: () -> Unit,
  onReset: () -> Unit,
  modifier: Modifier = Modifier,
) {
  val accentColor = MaterialTheme.colorScheme.tertiary
  val onAccentColor = MaterialTheme.colorScheme.onTertiary

  val phaseCue =
    when (state.phase) {
      BreathPhase.IDLE -> stringResource(R.string.breath_ready)
      BreathPhase.INHALE -> stringResource(R.string.breath_inhale)
      BreathPhase.HOLD_IN -> stringResource(R.string.breath_hold_in)
      BreathPhase.EXHALE -> stringResource(R.string.breath_exhale)
      BreathPhase.HOLD_OUT -> stringResource(R.string.breath_hold_out)
    }

  val secondsLeft = ceil(state.phaseRemainingMs.coerceAtLeast(0L) / 1000.0).toInt()

  Column(
    modifier =
      modifier
        .fillMaxSize()
        .verticalScroll(rememberScrollState())
        .padding(horizontal = 20.dp, vertical = 16.dp),
    horizontalAlignment = Alignment.CenterHorizontally,
  ) {
    Column(
      modifier = Modifier.fillMaxWidth().widthIn(max = 580.dp),
      horizontalAlignment = Alignment.CenterHorizontally,
    ) {
      // Serene Breath Banner
      Box(
        modifier =
          Modifier.fillMaxWidth().height(112.dp).clip(MaterialTheme.shapes.large)
      ) {
        Image(
          painter = painterResource(id = R.drawable.img_breath_calm_1797028309482),
          contentDescription = stringResource(R.string.breath_banner_desc),
          contentScale = ContentScale.Crop,
          modifier = Modifier.fillMaxSize(),
        )
        Box(
          modifier =
            Modifier.fillMaxSize()
              .background(
                Brush.horizontalGradient(
                  colors =
                    listOf(
                      Color(0xDC081C1E),
                      Color(0x90081C1E),
                      Color(0x38081C1E),
                    )
                )
              )
        )
        Row(
          modifier = Modifier.fillMaxSize().padding(horizontal = 20.dp, vertical = 16.dp),
          horizontalArrangement = Arrangement.SpaceBetween,
          verticalAlignment = Alignment.CenterVertically,
        ) {
          Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(
              text = stringResource(R.string.breath_title),
              style = MaterialTheme.typography.headlineMedium,
              color = Color.White,
            )
            Text(
              text = stringResource(R.string.breath_subtitle),
              style = MaterialTheme.typography.bodyMedium,
              color = Color.White.copy(alpha = 0.80f),
            )
          }
          Surface(
            color = accentColor.copy(alpha = 0.24f),
            shape = RoundedCornerShape(14.dp),
          ) {
            Text(
              text = stringResource(R.string.breath_cycles_format, state.completedCycles),
              style = MaterialTheme.typography.labelSmall,
              color = Color.White,
              modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp),
            )
          }
        }
      }

      Spacer(modifier = Modifier.height(22.dp))

      // Guided Breathing Orb
      BreathOrbCanvas(
        scale = state.orbScale,
        accentColor = accentColor,
        modifier = Modifier.size(260.dp),
      ) {
        Column(
          horizontalAlignment = Alignment.CenterHorizontally,
          verticalArrangement = Arrangement.spacedBy(6.dp),
          modifier = Modifier.padding(24.dp),
        ) {
          if (state.phase != BreathPhase.IDLE) {
            Text(
              text = "${secondsLeft}s",
              style = MaterialTheme.typography.displayMedium,
              color = MaterialTheme.colorScheme.onBackground,
              modifier = Modifier.testTag("breath_seconds_readout"),
            )
          }
          Text(
            text = phaseCue,
            style = MaterialTheme.typography.titleLarge,
            color = MaterialTheme.colorScheme.onBackground,
            textAlign = TextAlign.Center,
            modifier = Modifier.testTag("breath_phase_label"),
          )
        }
      }

      Spacer(modifier = Modifier.height(22.dp))

      TimerControlRow(
        isRunning = state.isRunning,
        hasStarted = state.phase != BreathPhase.IDLE,
        accentColor = accentColor,
        onPrimaryColor = onAccentColor,
        onToggle = onToggle,
        onReset = onReset,
        onSkip = null,
        primaryButtonTag = "breath_toggle_button",
        resetButtonTag = "breath_reset_button",
        skipButtonTag = "breath_skip_unused",
      )

      Spacer(modifier = Modifier.height(24.dp))

      // Breath Pattern Cards
      Column(
        modifier = Modifier.fillMaxWidth(),
        verticalArrangement = Arrangement.spacedBy(10.dp),
      ) {
        DefaultBreathPatterns.forEach { pattern ->
          val isSelected = pattern.id == state.selectedPattern.id
          Surface(
            modifier =
              Modifier.fillMaxWidth()
                .clip(MaterialTheme.shapes.medium)
                .minimumInteractiveComponentSize()
                .clickable { onSelectPattern(pattern) }
                .testTag("breath_pattern_${pattern.id}"),
            shape = MaterialTheme.shapes.medium,
            color =
              if (isSelected) MaterialTheme.colorScheme.tertiaryContainer
              else MaterialTheme.colorScheme.surfaceContainer,
            tonalElevation = if (isSelected) 3.dp else 1.dp,
          ) {
            Row(
              modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 14.dp),
              horizontalArrangement = Arrangement.SpaceBetween,
              verticalAlignment = Alignment.CenterVertically,
            ) {
              Column(
                modifier = Modifier.weight(1f),
                verticalArrangement = Arrangement.spacedBy(2.dp),
              ) {
                Text(
                  text = pattern.name,
                  style = MaterialTheme.typography.titleMedium,
                  color =
                    if (isSelected) MaterialTheme.colorScheme.onTertiaryContainer
                    else MaterialTheme.colorScheme.onSurface,
                )
                Text(
                  text = pattern.subtitle,
                  style = MaterialTheme.typography.bodyMedium,
                  color =
                    if (isSelected) MaterialTheme.colorScheme.onTertiaryContainer.copy(alpha = 0.8f)
                    else MaterialTheme.colorScheme.onSurfaceVariant,
                )
              }
              Surface(
                color =
                  if (isSelected) MaterialTheme.colorScheme.tertiary.copy(alpha = 0.22f)
                  else MaterialTheme.colorScheme.surfaceContainerHigh,
                shape = RoundedCornerShape(10.dp),
              ) {
                Text(
                  text = pattern.rhythmTag,
                  style = MaterialTheme.typography.labelSmall,
                  color =
                    if (isSelected) MaterialTheme.colorScheme.onTertiaryContainer
                    else MaterialTheme.colorScheme.onSurface,
                  modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
                )
              }
            }
          }
        }
      }
    }
  }
}
