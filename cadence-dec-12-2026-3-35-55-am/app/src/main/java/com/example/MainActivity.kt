package com.example

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Air
import androidx.compose.material.icons.filled.Repeat
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material.icons.filled.Timer
import androidx.compose.material.icons.outlined.Air
import androidx.compose.material.icons.outlined.Repeat
import androidx.compose.material.icons.outlined.Settings
import androidx.compose.material.icons.outlined.Timer
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationRail
import androidx.compose.material3.NavigationRailItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.NavDestination.Companion.hierarchy
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import com.example.audio.CadenceFeedback
import com.example.data.PreferencesRepository
import com.example.ui.CadenceViewModel
import com.example.ui.screens.BreathScreen
import com.example.ui.screens.FocusScreen
import com.example.ui.screens.IntervalsScreen
import com.example.ui.screens.SettingsScreen
import com.example.ui.theme.CadenceTheme

const val ROUTE_FOCUS = "focus"
const val ROUTE_INTERVALS = "intervals"
const val ROUTE_BREATH = "breath"
const val ROUTE_SETTINGS = "settings"

private data class CadenceDestination(
  val route: String,
  val labelRes: Int,
  val selectedIcon: ImageVector,
  val unselectedIcon: ImageVector,
  val testTag: String,
)

private val CadenceDestinations =
  listOf(
    CadenceDestination(
      route = ROUTE_FOCUS,
      labelRes = R.string.nav_focus,
      selectedIcon = Icons.Filled.Timer,
      unselectedIcon = Icons.Outlined.Timer,
      testTag = "nav_tab_focus",
    ),
    CadenceDestination(
      route = ROUTE_INTERVALS,
      labelRes = R.string.nav_intervals,
      selectedIcon = Icons.Filled.Repeat,
      unselectedIcon = Icons.Outlined.Repeat,
      testTag = "nav_tab_intervals",
    ),
    CadenceDestination(
      route = ROUTE_BREATH,
      labelRes = R.string.nav_breath,
      selectedIcon = Icons.Filled.Air,
      unselectedIcon = Icons.Outlined.Air,
      testTag = "nav_tab_breath",
    ),
    CadenceDestination(
      route = ROUTE_SETTINGS,
      labelRes = R.string.nav_settings,
      selectedIcon = Icons.Filled.Settings,
      unselectedIcon = Icons.Outlined.Settings,
      testTag = "nav_tab_settings",
    ),
  )

class MainActivity : ComponentActivity() {
  override fun onCreate(savedInstanceState: Bundle?) {
    super.onCreate(savedInstanceState)
    enableEdgeToEdge()

    val preferencesRepository = PreferencesRepository(applicationContext)
    val feedback = CadenceFeedback(applicationContext)

    setContent {
      val viewModel: CadenceViewModel =
        viewModel(factory = CadenceViewModel.Factory(preferencesRepository, feedback))
      CadenceApp(viewModel = viewModel)
    }
  }
}

@Composable
fun CadenceApp(viewModel: CadenceViewModel) {
  val preferences by viewModel.preferences.collectAsStateWithLifecycle()
  val focusState by viewModel.focusState.collectAsStateWithLifecycle()
  val intervalState by viewModel.intervalState.collectAsStateWithLifecycle()
  val breathState by viewModel.breathState.collectAsStateWithLifecycle()

  val isAnyRunning = focusState.isRunning || intervalState.isRunning || breathState.isRunning
  val view = LocalView.current
  DisposableEffect(isAnyRunning, preferences.keepScreenAwake) {
    view.keepScreenOn = isAnyRunning && preferences.keepScreenAwake
    onDispose { view.keepScreenOn = false }
  }

  CadenceTheme(themePreference = preferences.themePreference) {
    val navController = rememberNavController()
    val navBackStackEntry by navController.currentBackStackEntryAsState()
    val currentDestination = navBackStackEntry?.destination

    val navigateToRoute: (String) -> Unit = { route ->
      navController.navigate(route) {
        popUpTo(navController.graph.findStartDestination().id) { saveState = true }
        launchSingleTop = true
        restoreState = true
      }
    }

    BoxWithConstraints(modifier = Modifier.fillMaxSize()) {
      val useNavigationRail = maxWidth >= 600.dp

      Scaffold(
        modifier = Modifier.fillMaxSize(),
        containerColor = MaterialTheme.colorScheme.background,
        contentWindowInsets = WindowInsets.safeDrawing,
        bottomBar = {
          if (!useNavigationRail) {
            NavigationBar(
              containerColor = MaterialTheme.colorScheme.surfaceContainerLow,
              tonalElevation = 4.dp,
            ) {
              CadenceDestinations.forEach { dest ->
                val selected =
                  currentDestination?.hierarchy?.any { it.route == dest.route } == true
                NavigationBarItem(
                  selected = selected,
                  onClick = { navigateToRoute(dest.route) },
                  icon = {
                    Icon(
                      imageVector = if (selected) dest.selectedIcon else dest.unselectedIcon,
                      contentDescription = stringResource(dest.labelRes),
                    )
                  },
                  label = {
                    Text(
                      text = stringResource(dest.labelRes),
                      style = MaterialTheme.typography.labelMedium,
                    )
                  },
                  modifier = Modifier.testTag(dest.testTag),
                )
              }
            }
          }
        },
      ) { innerPadding ->
        Row(modifier = Modifier.fillMaxSize().padding(innerPadding)) {
          if (useNavigationRail) {
            NavigationRail(
              modifier = Modifier.fillMaxHeight(),
              containerColor = MaterialTheme.colorScheme.surfaceContainerLow,
            ) {
              CadenceDestinations.forEach { dest ->
                val selected =
                  currentDestination?.hierarchy?.any { it.route == dest.route } == true
                NavigationRailItem(
                  selected = selected,
                  onClick = { navigateToRoute(dest.route) },
                  icon = {
                    Icon(
                      imageVector = if (selected) dest.selectedIcon else dest.unselectedIcon,
                      contentDescription = stringResource(dest.labelRes),
                    )
                  },
                  label = {
                    Text(
                      text = stringResource(dest.labelRes),
                      style = MaterialTheme.typography.labelMedium,
                    )
                  },
                  modifier = Modifier.testTag(dest.testTag),
                )
              }
            }
          }

          NavHost(
            navController = navController,
            startDestination = ROUTE_FOCUS,
            modifier = Modifier.weight(1f).fillMaxHeight(),
          ) {
            composable(ROUTE_FOCUS) {
              FocusScreen(
                state = focusState,
                onSelectPreset = viewModel::selectFocusPreset,
                onApplyCustom = viewModel::applyCustomFocusDurations,
                onToggle = viewModel::toggleFocusTimer,
                onReset = viewModel::resetFocusTimer,
                onSkip = viewModel::skipFocusPhase,
              )
            }
            composable(ROUTE_INTERVALS) {
              IntervalsScreen(
                state = intervalState,
                onSelectPreset = viewModel::selectIntervalPreset,
                onAdjustWork = viewModel::adjustIntervalWork,
                onAdjustRest = viewModel::adjustIntervalRest,
                onAdjustRounds = viewModel::adjustIntervalRounds,
                onToggle = viewModel::toggleIntervalTimer,
                onReset = viewModel::resetIntervalTimer,
                onSkip = viewModel::skipIntervalPhase,
              )
            }
            composable(ROUTE_BREATH) {
              BreathScreen(
                state = breathState,
                onSelectPattern = viewModel::selectBreathPattern,
                onToggle = viewModel::toggleBreathSession,
                onReset = viewModel::resetBreathSession,
              )
            }
            composable(ROUTE_SETTINGS) {
              SettingsScreen(
                preferences = preferences,
                onThemeChange = viewModel::setThemePreference,
                onHapticsChange = viewModel::setHapticsEnabled,
                onSoundChange = viewModel::setSoundEnabled,
                onAutoAdvanceChange = viewModel::setAutoAdvanceFocus,
                onKeepAwakeChange = viewModel::setKeepScreenAwake,
                onTestCue = viewModel::triggerTestCue,
              )
            }
          }
        }
      }
    }
  }
}
