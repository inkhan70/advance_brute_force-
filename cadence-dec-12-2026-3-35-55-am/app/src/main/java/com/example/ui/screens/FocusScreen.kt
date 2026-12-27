package com.example.ui.screens

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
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
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Tune
import androidx.compose.material.icons.rounded.LocalFireDepartment
import androidx.compose.material.icons.rounded.Schedule
import androidx.compose.material3.Button
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Slider
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.minimumInteractiveComponentSize
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.example.R
import com.example.model.DefaultFocusPresets
import com.example.model.FocusPhase
import com.example.model.FocusUiState
import com.example.ui.components.PrecisionDial
import com.example.ui.components.TimerControlRow
import com.example.ui.components.formatClockMs
import kotlin.math.roundToInt

@OptIn(ExperimentalLayoutApi::class, ExperimentalMaterial3Api::class)
@Composable
fun FocusScreen(
  state: FocusUiState,
  onSelectPreset: (String) -> Unit,
  onApplyCustom: (Int, Int) -> Unit,
  onToggle: () -> Unit,
  onReset: () -> Unit,
  onSkip: () -> Unit,
  modifier: Modifier = Modifier,
) {
  var showCustomSheet by remember { mutableStateOf(false) }

  val phaseColor =
    when (state.phase) {
      FocusPhase.WORK -> MaterialTheme.colorScheme.primary
      FocusPhase.SHORT_BREAK -> MaterialTheme.colorScheme.tertiary
      FocusPhase.LONG_BREAK -> MaterialTheme.colorScheme.secondary
    }
  val onPhaseColor =
    when (state.phase) {
      FocusPhase.WORK -> MaterialTheme.colorScheme.onPrimary
      FocusPhase.SHORT_BREAK -> MaterialTheme.colorScheme.onTertiary
      FocusPhase.LONG_BREAK -> MaterialTheme.colorScheme.onSecondary
    }
  val phaseTitle =
    when (state.phase) {
      FocusPhase.WORK -> stringResource(R.string.focus_phase_work)
      FocusPhase.SHORT_BREAK -> stringResource(R.string.focus_phase_short_break)
      FocusPhase.LONG_BREAK -> stringResource(R.string.focus_phase_long_break)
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
      // Atmospheric Hero Card
      Box(
        modifier =
          Modifier.fillMaxWidth().height(118.dp).clip(MaterialTheme.shapes.large)
      ) {
        Image(
          painter = painterResource(id = R.drawable.img_focus_horizon_1797028308063),
          contentDescription = stringResource(R.string.focus_banner_desc),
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
                      Color(0xD80E1116),
                      Color(0x880E1116),
                      Color(0x400E1116),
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
              text = stringResource(R.string.app_name),
              style = MaterialTheme.typography.headlineMedium,
              color = Color.White,
            )
            Text(
              text = stringResource(R.string.focus_subtitle),
              style = MaterialTheme.typography.bodyMedium,
              color = Color.White.copy(alpha = 0.78f),
            )
          }
          Surface(
            color = phaseColor.copy(alpha = 0.22f),
            shape = RoundedCornerShape(16.dp),
          ) {
            Text(
              text = stringResource(R.string.focus_cycle_format, state.currentCycle, state.totalCycles),
              style = MaterialTheme.typography.labelSmall,
              color = Color.White,
              modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp),
            )
          }
        }
      }

      Spacer(modifier = Modifier.height(24.dp))

      // Precision Dial
      PrecisionDial(
        progress = state.progress,
        accentColor = phaseColor,
        isRunning = state.isRunning,
        modifier = Modifier.size(276.dp),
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
              text = phaseTitle.uppercase(),
              style = MaterialTheme.typography.labelSmall,
              color = phaseColor,
              modifier = Modifier.padding(horizontal = 12.dp, vertical = 4.dp),
            )
          }
          Text(
            text = formatClockMs(state.remainingMs),
            style = MaterialTheme.typography.displayLarge,
            color = MaterialTheme.colorScheme.onBackground,
            modifier = Modifier.testTag("focus_timer_readout"),
          )
          Text(
            text = stringResource(R.string.focus_block_minutes, (state.totalDurationMs / 60_000L).toInt()),
            style = MaterialTheme.typography.labelMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
          )
        }
      }

      Spacer(modifier = Modifier.height(24.dp))

      // Timer Action Controls
      TimerControlRow(
        isRunning = state.isRunning,
        hasStarted = state.remainingMs < state.totalDurationMs,
        accentColor = phaseColor,
        onPrimaryColor = onPhaseColor,
        onToggle = onToggle,
        onReset = onReset,
        onSkip = onSkip,
        primaryButtonTag = "focus_toggle_button",
        resetButtonTag = "focus_reset_button",
        skipButtonTag = "focus_skip_button",
      )

      Spacer(modifier = Modifier.height(24.dp))

      // Session Metrics Strip
      Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(12.dp),
      ) {
        SessionMetricCard(
          icon = {
            Icon(
              imageVector = Icons.Rounded.LocalFireDepartment,
              contentDescription = null,
              tint = MaterialTheme.colorScheme.primary,
              modifier = Modifier.size(20.dp),
            )
          },
          label = stringResource(R.string.focus_sessions_completed, state.completedWorkSessions),
          modifier = Modifier.weight(1f),
        )
        SessionMetricCard(
          icon = {
            Icon(
              imageVector = Icons.Rounded.Schedule,
              contentDescription = null,
              tint = MaterialTheme.colorScheme.tertiary,
              modifier = Modifier.size(20.dp),
            )
          },
          label = stringResource(R.string.focus_minutes_logged, state.totalFocusedMinutes),
          modifier = Modifier.weight(1f),
        )
      }

      Spacer(modifier = Modifier.height(20.dp))

      // Presets Card
      Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = MaterialTheme.shapes.medium,
        color = MaterialTheme.colorScheme.surfaceContainer,
        tonalElevation = 2.dp,
      ) {
        Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
          Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
          ) {
            Text(
              text = stringResource(R.string.focus_presets_label),
              style = MaterialTheme.typography.titleMedium,
              color = MaterialTheme.colorScheme.onSurface,
            )
            TextButton(
              onClick = { showCustomSheet = true },
              modifier = Modifier.minimumInteractiveComponentSize().testTag("focus_custom_edit_button"),
            ) {
              Icon(
                imageVector = Icons.Outlined.Tune,
                contentDescription = null,
                modifier = Modifier.size(18.dp),
              )
              Spacer(modifier = Modifier.size(6.dp))
              Text(text = stringResource(R.string.focus_custom_edit))
            }
          }

          FlowRow(
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
          ) {
            DefaultFocusPresets.forEach { preset ->
              val isSelected = state.selectedPresetId == preset.id
              val labelText =
                if (preset.id == "custom") {
                  stringResource(
                    R.string.focus_custom_chip_format,
                    state.customWorkMinutes,
                    state.customBreakMinutes,
                  )
                } else {
                  preset.label
                }
              FilterChip(
                selected = isSelected,
                onClick = {
                  if (preset.id == "custom") {
                    showCustomSheet = true
                  } else {
                    onSelectPreset(preset.id)
                  }
                },
                label = { Text(labelText, style = MaterialTheme.typography.labelLarge) },
                modifier = Modifier.minimumInteractiveComponentSize().testTag("focus_preset_${preset.id}"),
                colors =
                  FilterChipDefaults.filterChipColors(
                    selectedContainerColor = MaterialTheme.colorScheme.primaryContainer,
                    selectedLabelColor = MaterialTheme.colorScheme.onPrimaryContainer,
                  ),
              )
            }
          }
        }
      }
    }
  }

  if (showCustomSheet) {
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    var draftWork by remember(state.customWorkMinutes) { mutableIntStateOf(state.customWorkMinutes) }
    var draftBreak by remember(state.customBreakMinutes) { mutableIntStateOf(state.customBreakMinutes) }

    ModalBottomSheet(
      onDismissRequest = { showCustomSheet = false },
      sheetState = sheetState,
      containerColor = MaterialTheme.colorScheme.surface,
    ) {
      Column(
        modifier = Modifier.fillMaxWidth().padding(horizontal = 24.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp),
      ) {
        Text(
          text = stringResource(R.string.focus_custom_title),
          style = MaterialTheme.typography.headlineSmall,
        )

        Column {
          Text(
            text = stringResource(R.string.focus_work_minutes_label, draftWork),
            style = MaterialTheme.typography.titleMedium,
          )
          Slider(
            value = draftWork.toFloat(),
            onValueChange = { draftWork = (it / 5f).roundToInt() * 5 },
            valueRange = 5f..90f,
            steps = 16,
            modifier = Modifier.testTag("custom_work_slider"),
          )
        }

        Column {
          Text(
            text = stringResource(R.string.focus_break_minutes_label, draftBreak),
            style = MaterialTheme.typography.titleMedium,
          )
          Slider(
            value = draftBreak.toFloat(),
            onValueChange = { draftBreak = it.roundToInt() },
            valueRange = 1f..30f,
            modifier = Modifier.testTag("custom_break_slider"),
          )
        }

        Button(
          onClick = {
            onApplyCustom(draftWork, draftBreak)
            showCustomSheet = false
          },
          modifier =
            Modifier.fillMaxWidth().height(52.dp).testTag("apply_custom_focus_button"),
          shape = MaterialTheme.shapes.medium,
        ) {
          Text(
            text = stringResource(R.string.focus_apply),
            style = MaterialTheme.typography.titleMedium,
          )
        }
        Spacer(modifier = Modifier.height(16.dp))
      }
    }
  }
}

@Composable
private fun SessionMetricCard(
  icon: @Composable () -> Unit,
  label: String,
  modifier: Modifier = Modifier,
) {
  Surface(
    modifier = modifier,
    shape = MaterialTheme.shapes.medium,
    color = MaterialTheme.colorScheme.surfaceContainer,
    tonalElevation = 1.dp,
  ) {
    Row(
      modifier = Modifier.padding(horizontal = 14.dp, vertical = 14.dp),
      verticalAlignment = Alignment.CenterVertically,
      horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
      icon()
      Text(
        text = label,
        style = MaterialTheme.typography.labelLarge,
        color = MaterialTheme.colorScheme.onSurface,
      )
    }
  }
}
