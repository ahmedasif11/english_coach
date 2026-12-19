import 'package:flutter/material.dart';

import '../app_state.dart';
import '../screens/progress_screen.dart';
import '../screens/talk_screen.dart';
import '../screens/today_screen.dart';
import '../theme/tokens.dart';

/// Signed-in shell: Today / Talk (centre) / You bottom navigation.
///
/// Settings and sign-out are not in the shell. They live under You → Settings.
class ConsoleScaffold extends StatefulWidget {
  const ConsoleScaffold({super.key, required this.appState, this.initialIndex = 0});

  final AppState appState;
  final int initialIndex;

  @override
  State<ConsoleScaffold> createState() => _ConsoleScaffoldState();
}

class _ConsoleScaffoldState extends State<ConsoleScaffold> {
  late int _index;
  final _progressKey = GlobalKey<ProgressScreenState>();

  @override
  void initState() {
    super.initState();
    _index = widget.initialIndex;
  }

  void _onNavSelected(int i) {
    setState(() => _index = i);
    if (i == 2) {
      _progressKey.currentState?.reload();
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.canvas,
      body: IndexedStack(
        index: _index,
        children: [
          TodayScreen(appState: widget.appState, embedded: true),
          TalkScreen(appState: widget.appState, embedded: true),
          ProgressScreen(key: _progressKey, appState: widget.appState),
        ],
      ),
      bottomNavigationBar: DecoratedBox(
        decoration: const BoxDecoration(
          color: AppColors.canvas,
          border: Border(top: BorderSide(color: AppColors.hairline)),
        ),
        child: SafeArea(
          top: false,
          child: NavigationBarTheme(
            data: NavigationBarThemeData(
              labelTextStyle: WidgetStateProperty.resolveWith((states) {
                final selected = states.contains(WidgetState.selected);
                return TextStyle(
                  fontSize: AppTypography.captionSize,
                  fontWeight: selected ? FontWeight.w700 : FontWeight.w500,
                  color: selected ? AppColors.accent : AppColors.inkMuted,
                );
              }),
            ),
            child: NavigationBar(
              height: 68,
              backgroundColor: AppColors.canvas,
              surfaceTintColor: Colors.transparent,
              shadowColor: Colors.transparent,
              elevation: 0,
              indicatorColor: Colors.transparent,
              labelBehavior: NavigationDestinationLabelBehavior.alwaysShow,
              selectedIndex: _index,
              onDestinationSelected: _onNavSelected,
              destinations: const [
                NavigationDestination(
                  icon: Icon(Icons.today_outlined, color: AppColors.inkMuted),
                  selectedIcon: Icon(Icons.today, color: AppColors.accent),
                  label: 'Today',
                ),
                NavigationDestination(
                  icon: _TalkMark(selected: false),
                  selectedIcon: _TalkMark(selected: true),
                  label: 'Talk',
                ),
                NavigationDestination(
                  icon: Icon(Icons.person_outline_rounded, color: AppColors.inkMuted),
                  selectedIcon: Icon(Icons.person_rounded, color: AppColors.accent),
                  label: 'You',
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// The one solid mark in the bar: Talk is the thing you come here to do.
class _TalkMark extends StatelessWidget {
  const _TalkMark({required this.selected});

  final bool selected;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: 52,
      height: 34,
      alignment: Alignment.center,
      decoration: BoxDecoration(
        color: selected ? AppColors.accentPressed : AppColors.accent,
        borderRadius: BorderRadius.circular(AppRadius.radiusMd + 2),
      ),
      child: const Icon(Icons.mic_rounded, size: 22, color: AppColors.onAccent),
    );
  }
}
