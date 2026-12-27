package com.example.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Add
import androidx.compose.material.icons.rounded.Remove
import androidx.compose.material3.FilledTonalIconButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.minimumInteractiveComponentSize
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.example.R
import com.example.model.DefaultIntervalPresets
import com.example.model.IntervalPhase
import com.example.model.IntervalPreset
import com.example.model.IntervalUiState
import com.example.ui.components.PrecisionDial
import com.example.ui.components.TimerControlRow
import com.example.ui.components.formatClockMs

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun IntervalsScreen(
  state: IntervalUiState,
  onSelectPreset: (IntervalPreset) -> Unit,
  onAdjustWork: (Int) -> Unit,
  onAdjustRest: (Int) -> Unit,
  onAdjustRounds: (Int) -> Unit,
  onToggle: () -> Unit,
  onReset: () -> Unit,
  onSkip: () -> Unit,
  modifier: Modifier = Modifier,
) {
  val phaseColor =
    when (state.phase) {
      IntervalPhase.IDLE,
      IntervalPhase.PREP -> MaterialTheme.colorScheme.primary
      IntervalPhase.WORK -> MaterialTheme.colorScheme.secondary
      IntervalPhase.REST,
      IntervalPhase.COMPLETE -> MaterialTheme.colorScheme.tertiary
    }
  val onPhaseColor =
    when (state.phase) {
      IntervalPhase.IDLE,
      IntervalPhase.PREP -> MaterialTheme.colorScheme.onPrimary
      IntervalPhase.WORK -> MaterialTheme.colorScheme.onSecondary
      IntervalPhase.REST,
      IntervalPhase.COMPLETE -> MaterialTheme.colorScheme.onTertiary
    }
  val phaseLabel =
    when (state.phase) {
      IntervalPhase.IDLE -> stringResource(R.string.intervals_phase_ready)
      IntervalPhase.PREP -> stringResource(R.string.intervals_phase_prep)
      IntervalPhase.WORK -> stringResource(R.string.intervals_phase_work)
      IntervalPhase.REST -> stringResource(R.string.intervals_phase_rest)
      IntervalPhase.COMPLETE -> stringResource(R.string.intervals_phase_complete)
    }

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
      // Header
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
      ) {
        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
          Text(
            text = stringResource(R.string.intervals_title),
            style = MaterialTheme.typography.headlineMedium,
            color = MaterialTheme.colorScheme.onBackground,
          )
          Text(
            text = stringResource(R.string.intervals_subtitle),
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
          )
        }
        Surface(
          shape = RoundedCornerShape(14.dp),
          color = MaterialTheme.colorScheme.surfaceContainerHigh,
        ) {
          Text(
            text =
              stringResource(
                R.string.intervals_total_format,
                formatClockMs(state.totalSessionSeconds * 1_000L),
              ),
            style = MaterialTheme.typography.labelSmall,
            color = MaterialTheme.colorScheme.onSurface,
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 7.dp),
          )
        }
      }

      Spacer(modifier = Modifier.height(20.dp))

      // Interval Dial
      PrecisionDial(
        progress = state.phaseProgress,
        accentColor = phaseColor,
        isRunning = state.isRunning,
        modifier = Modifier.size(264.dp),
      ) {
        Column(
          horizontalAlignment = Alignment.CenterHorizontally,
          verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
          Surface(
            color = phaseColor.copy(alpha = 0.16f),
            shape = RoundedCornerShape(12.dp),
          ) {
            Text(
              text = phaseLabel.uppercase(),
              style = MaterialTheme.typography.labelSmall,
              color = phaseColor,
              modifier = Modifier.padding(horizontal = 12.dp, vertical = 4.dp),
            )
          }
          Text(
            text = formatClockMs(state.remainingMs),
            style = MaterialTheme.typography.displayLarge,
            color = MaterialTheme.colorScheme.onBackground,
            modifier = Modifier.testTag("intervals_timer_readout"),
          )
          Text(
            text = stringResource(R.string.intervals_round_format, state.currentRound, state.totalRounds),
            style = MaterialTheme.typography.labelLarge,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
          )
        }
      }

      Spacer(modifier = Modifier.height(22.dp))

      TimerControlRow(
        isRunning = state.isRunning,
        hasStarted = state.phase != IntervalPhase.IDLE,
        accentColor = phaseColor,
        onPrimaryColor = onPhaseColor,
        onToggle = onToggle,
        onReset = onReset,
        onSkip = onSkip,
        primaryButtonTag = "intervals_toggle_button",
        resetButtonTag = "intervals_reset_button",
        skipButtonTag = "intervals_skip_button",
      )

      Spacer(modifier = Modifier.height(24.dp))

      // Work / Rest / Rounds Steppers
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
      ) {
        IntervalStepperCard(
          label = stringResource(R.string.intervals_work_sec),
          valueText = "${state.workSeconds}s",
          enabled = !state.isRunning,
          onDecrease = { onAdjustWork(-5) },
          onIncrease = { onAdjustWork(5) },
          testTagPrefix = "work_stepper",
          modifier = Modifier.weight(1f),
        )
        IntervalStepperCard(
          label = stringResource(R.string.intervals_rest_sec),
          valueText = "${state.restSeconds}s",
          enabled = !state.isRunning,
          onDecrease = { onAdjustRest(-5) },
          onIncrease = { onAdjustRest(5) },
          testTagPrefix = "rest_stepper",
          modifier = Modifier.weight(1f),
        )
        IntervalStepperCard(
          label = stringResource(R.string.intervals_rounds_count),
          valueText = "${state.totalRounds}",
          enabled = !state.isRunning,
          onDecrease = { onAdjustRounds(-1) },
          onIncrease = { onAdjustRounds(1) },
          testTagPrefix = "rounds_stepper",
          modifier = Modifier.weight(1f),
        )
      }

      Spacer(modifier = Modifier.height(16.dp))

      // Interval Presets
      Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = MaterialTheme.shapes.medium,
        color = MaterialTheme.colorScheme.surfaceContainer,
        tonalElevation = 2.dp,
      ) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
          Text(
            text = stringResource(R.string.intervals_templates),
            style = MaterialTheme.typography.titleMedium,
            color = MaterialTheme.colorScheme.onSurface,
          )
          FlowRow(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
          ) {
            DefaultIntervalPresets.forEach { preset ->
              FilterChip(
                selected = state.selectedPresetId == preset.id,
                onClick = { onSelectPreset(preset) },
                label = { Text(preset.label, style = MaterialTheme.typography.labelLarge) },
                modifier =
                  Modifier.minimumInteractiveComponentSize().testTag("interval_preset_${preset.id}"),
                colors =
                  FilterChipDefaults.filterChipColors(
                    selectedContainerColor = MaterialTheme.colorScheme.secondaryContainer,
                    selectedLabelColor = MaterialTheme.colorScheme.onSecondaryContainer,
                  ),
              )
            }
          }
        }
      }
    }
  }
}

@Composable
private fun IntervalStepperCard(
  label: String,
  valueText: String,
  enabled: Boolean,
  onDecrease: () -> Unit,
  onIncrease: () -> Unit,
  testTagPrefix: String,
  modifier: Modifier = Modifier,
) {
  Surface(
    modifier = modifier,
    shape = MaterialTheme.shapes.medium,
    color = MaterialTheme.colorScheme.surfaceContainer,
    tonalElevation = 1.dp,
  ) {
    Column(
      modifier = Modifier.padding(horizontal = 10.dp, vertical = 12.dp),
      horizontalAlignment = Alignment.CenterHorizontally,
      verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
      Text(
        text = label,
        style = MaterialTheme.typography.labelMedium,
        color = MaterialTheme.colorScheme.onSurfaceVariant,
      )
      Text(
        text = valueText,
        style = MaterialTheme.typography.titleLarge,
        color = MaterialTheme.colorScheme.onSurface,
      )
      Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        FilledTonalIconButton(
          onClick = onDecrease,
          enabled = enabled,
          modifier = Modifier.size(48.dp).testTag("${testTagPrefix}_dec"),
          shape = CircleShape,
        ) {
          Icon(
            imageVector = Icons.Rounded.Remove,
            contentDescription = stringResource(R.string.cd_decrease),
            modifier = Modifier.size(18.dp),
          )
        }
        FilledTonalIconButton(
          onClick = onIncrease,
          enabled = enabled,
          modifier = Modifier.size(48.dp).testTag("${testTagPrefix}_inc"),
          shape = CircleShape,
        ) {
          Icon(
            imageVector = Icons.Rounded.Add,
            contentDescription = stringResource(R.string.cd_increase),
            modifier = Modifier.size(18.dp),
          )
        }
      }
    }
  }
}
