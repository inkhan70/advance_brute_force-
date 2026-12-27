package com.example.ui.components

import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Pause
import androidx.compose.material.icons.rounded.PlayArrow
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.SkipNext
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.FilledTonalIconButton
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButtonDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.minimumInteractiveComponentSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import com.example.R
import kotlin.math.PI
import kotlin.math.ceil
import kotlin.math.cos
import kotlin.math.sin

fun formatClockMs(ms: Long): String {
  val totalSeconds = ceil(ms.coerceAtLeast(0L) / 1000.0).toLong()
  val minutes = totalSeconds / 60L
  val seconds = totalSeconds % 60L
  return "%02d:%02d".format(minutes, seconds)
}

@Composable
fun PrecisionDial(
  progress: Float,
  accentColor: Color,
  isRunning: Boolean,
  modifier: Modifier = Modifier,
  content: @Composable BoxScope.() -> Unit,
) {
  val animatedProgress by
    animateFloatAsState(
      targetValue = progress.coerceIn(0f, 1f),
      animationSpec = tween(durationMillis = 120),
      label = "dialProgress",
    )
  val animatedColor by
    animateColorAsState(
      targetValue = accentColor,
      animationSpec = spring(stiffness = Spring.StiffnessMediumLow),
      label = "dialAccent",
    )
  val trackColor = MaterialTheme.colorScheme.outlineVariant
  val surfaceGlow = animatedColor.copy(alpha = if (isRunning) 0.14f else 0.06f)

  Box(modifier = modifier, contentAlignment = Alignment.Center) {
    Canvas(modifier = Modifier.fillMaxSize()) {
      val minDim = size.minDimension
      val strokeWidth = minDim * 0.048f
      val padding = strokeWidth * 1.4f
      val arcSize = Size(minDim - padding * 2f, minDim - padding * 2f)
      val topLeft =
        Offset((size.width - arcSize.width) / 2f, (size.height - arcSize.height) / 2f)
      val center = Offset(size.width / 2f, size.height / 2f)
      val radius = arcSize.width / 2f

      // Subtle ambient radial glow
      drawCircle(
        brush =
          Brush.radialGradient(
            colors = listOf(surfaceGlow, Color.Transparent),
            center = center,
            radius = radius * 1.15f,
          ),
        radius = radius * 1.15f,
        center = center,
      )

      // 60 subtle instrument tick marks around the perimeter
      val outerTickRadius = radius + strokeWidth * 0.9f
      for (i in 0 until 60) {
        val angleRad = (i * 6.0 - 90.0) * PI / 180.0
        val isMajor = i % 5 == 0
        val tickLen = if (isMajor) strokeWidth * 0.45f else strokeWidth * 0.22f
        val start =
          Offset(
            x = center.x + ((outerTickRadius - tickLen) * cos(angleRad)).toFloat(),
            y = center.y + ((outerTickRadius - tickLen) * sin(angleRad)).toFloat(),
          )
        val end =
          Offset(
            x = center.x + (outerTickRadius * cos(angleRad)).toFloat(),
            y = center.y + (outerTickRadius * sin(angleRad)).toFloat(),
          )
        drawLine(
          color = trackColor.copy(alpha = if (isMajor) 0.7f else 0.35f),
          start = start,
          end = end,
          strokeWidth = if (isMajor) 2.5f else 1.5f,
          cap = StrokeCap.Round,
        )
      }

      // Base ring track
      drawArc(
        color = trackColor.copy(alpha = 0.45f),
        startAngle = -90f,
        sweepAngle = 360f,
        useCenter = false,
        topLeft = topLeft,
        size = arcSize,
        style = Stroke(width = strokeWidth, cap = StrokeCap.Round),
      )

      // Active progress arc
      val sweep = animatedProgress * 360f
      if (sweep > 0.5f) {
        drawArc(
          brush =
            Brush.sweepGradient(
              colors = listOf(animatedColor.copy(alpha = 0.65f), animatedColor),
              center = center,
            ),
          startAngle = -90f,
          sweepAngle = sweep,
          useCenter = false,
          topLeft = topLeft,
          size = arcSize,
          style = Stroke(width = strokeWidth, cap = StrokeCap.Round),
        )

        // Luminous leading indicator dot
        val tipAngleRad = ((sweep - 90f) * PI / 180.0)
        val tipOffset =
          Offset(
            x = center.x + (radius * cos(tipAngleRad)).toFloat(),
            y = center.y + (radius * sin(tipAngleRad)).toFloat(),
          )
        drawCircle(color = animatedColor.copy(alpha = 0.32f), radius = strokeWidth * 0.85f, center = tipOffset)
        drawCircle(color = Color.White.copy(alpha = 0.92f), radius = strokeWidth * 0.34f, center = tipOffset)
      }
    }

    content()
  }
}

@Composable
fun BreathOrbCanvas(
  scale: Float,
  accentColor: Color,
  modifier: Modifier = Modifier,
  content: @Composable BoxScope.() -> Unit,
) {
  val animatedScale by
    animateFloatAsState(
      targetValue = scale.coerceIn(0.35f, 1.05f),
      animationSpec = tween(durationMillis = 80),
      label = "breathOrbScale",
    )

  Box(modifier = modifier, contentAlignment = Alignment.Center) {
    Canvas(modifier = Modifier.fillMaxSize()) {
      val center = Offset(size.width / 2f, size.height / 2f)
      val maxRadius = size.minDimension * 0.46f
      val currentRadius = maxRadius * animatedScale

      // Outer guide halo
      drawCircle(
        color = accentColor.copy(alpha = 0.10f),
        radius = maxRadius,
        center = center,
        style = Stroke(width = 2.dp.toPx()),
      )

      // Three layered concentric breathing rings
      drawCircle(
        color = accentColor.copy(alpha = 0.14f),
        radius = currentRadius * 1.08f,
        center = center,
      )
      drawCircle(
        color = accentColor.copy(alpha = 0.24f),
        radius = currentRadius * 0.86f,
        center = center,
      )
      drawCircle(
        brush =
          Brush.radialGradient(
            colors =
              listOf(accentColor.copy(alpha = 0.65f), accentColor.copy(alpha = 0.32f)),
            center = center,
            radius = currentRadius * 0.68f,
          ),
        radius = currentRadius * 0.68f,
        center = center,
      )
    }
    content()
  }
}

@Composable
fun TimerControlRow(
  isRunning: Boolean,
  hasStarted: Boolean,
  accentColor: Color,
  onPrimaryColor: Color,
  onToggle: () -> Unit,
  onReset: () -> Unit,
  onSkip: (() -> Unit)?,
  primaryButtonTag: String,
  resetButtonTag: String,
  skipButtonTag: String,
  modifier: Modifier = Modifier,
) {
  val haptics = LocalHapticFeedback.current
  val primaryLabel =
    when {
      isRunning -> stringResource(R.string.action_pause)
      hasStarted -> stringResource(R.string.action_resume)
      else -> stringResource(R.string.action_start)
    }

  Row(
    modifier = modifier,
    horizontalArrangement = Arrangement.spacedBy(16.dp),
    verticalAlignment = Alignment.CenterVertically,
  ) {
    FilledTonalIconButton(
      onClick = {
        haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
        onReset()
      },
      modifier = Modifier.size(54.dp).minimumInteractiveComponentSize().testTag(resetButtonTag),
      shape = CircleShape,
      colors =
        IconButtonDefaults.filledTonalIconButtonColors(
          containerColor = MaterialTheme.colorScheme.surfaceContainerHigh,
          contentColor = MaterialTheme.colorScheme.onSurface,
        ),
    ) {
      Icon(
        imageVector = Icons.Rounded.Refresh,
        contentDescription = stringResource(R.string.cd_reset_timer),
      )
    }

    Button(
      onClick = {
        haptics.performHapticFeedback(HapticFeedbackType.LongPress)
        onToggle()
      },
      modifier =
        Modifier.height(58.dp).width(168.dp).minimumInteractiveComponentSize().testTag(primaryButtonTag),
      shape = RoundedCornerShape(29.dp),
      colors =
        ButtonDefaults.buttonColors(
          containerColor = accentColor,
          contentColor = onPrimaryColor,
        ),
      elevation = ButtonDefaults.buttonElevation(defaultElevation = 4.dp),
    ) {
      AnimatedContent(targetState = isRunning, label = "playPauseIcon") { running ->
        Icon(
          imageVector = if (running) Icons.Rounded.Pause else Icons.Rounded.PlayArrow,
          contentDescription = stringResource(R.string.cd_play_pause),
          modifier = Modifier.size(24.dp),
        )
      }
      Spacer(modifier = Modifier.width(8.dp))
      Text(
        text = primaryLabel,
        style = MaterialTheme.typography.titleMedium,
        modifier = Modifier.padding(end = 4.dp),
      )
    }

    if (onSkip != null) {
      FilledTonalIconButton(
        onClick = {
          haptics.performHapticFeedback(HapticFeedbackType.TextHandleMove)
          onSkip()
        },
        modifier = Modifier.size(54.dp).minimumInteractiveComponentSize().testTag(skipButtonTag),
        shape = CircleShape,
        colors =
          IconButtonDefaults.filledTonalIconButtonColors(
            containerColor = MaterialTheme.colorScheme.surfaceContainerHigh,
            contentColor = MaterialTheme.colorScheme.onSurface,
          ),
      ) {
        Icon(
          imageVector = Icons.Rounded.SkipNext,
          contentDescription = stringResource(R.string.cd_skip_phase),
        )
      }
    }
  }
}
