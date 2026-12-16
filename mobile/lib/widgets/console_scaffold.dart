import 'package:flutter/material.dart';

import '../app_state.dart';
import '../screens/progress_screen.dart';
import '../screens/talk_screen.dart';
import '../screens/today_screen.dart';
import '../theme/tokens.dart';

/// Signed-in shell: Today / Talk (centre) / You bottom navigation.
class ConsoleScaffold extends StatefulWidget {
  const ConsoleScaffold({super.key, required this.appState, this.initialIndex = 0});

  final AppState appState;
  final int initialIndex;

  @override
  State<ConsoleScaffold> createState() => _ConsoleScaffoldState();
}

class _ConsoleScaffoldState extends State<ConsoleScaffold> {
  late int _index;

  @override
  void initState() {
    super.initState();
    _index = widget.initialIndex;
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
          ProgressScreen(appState: widget.appState),
        ],
      ),
      bottomNavigationBar: DecoratedBox(
        decoration: const BoxDecoration(
          color: AppColors.surface,
          border: Border(
            top: BorderSide(color: AppColors.hairline),
          ),
        ),
        child: SafeArea(
          top: false,
          child: NavigationBarTheme(
            data: NavigationBarThemeData(
              labelTextStyle: WidgetStateProperty.resolveWith((states) {
                final selected = states.contains(WidgetState.selected);
                return TextStyle(
                  fontSize: AppTypography.captionSize,
                  fontWeight: selected ? FontWeight.w600 : FontWeight.w500,
                  color: selected ? AppColors.accent : AppColors.inkMuted,
                );
              }),
              iconTheme: WidgetStateProperty.resolveWith((states) {
                return const IconThemeData(size: 24);
              }),
            ),
            child: NavigationBar(
              height: 72,
              backgroundColor: AppColors.surface,
              surfaceTintColor: Colors.transparent,
              shadowColor: Colors.transparent,
              elevation: 0,
              indicatorColor: AppColors.accent.withValues(alpha: 0.14),
              labelBehavior: NavigationDestinationLabelBehavior.alwaysShow,
              selectedIndex: _index,
              onDestinationSelected: (i) => setState(() => _index = i),
              destinations: [
              _navDestination(
                label: 'Today',
                icon: Icons.wb_sunny_outlined,
                selectedIcon: Icons.wb_sunny,
                emphasized: false,
              ),
              _navDestination(
                label: 'Talk',
                icon: Icons.mic_none_rounded,
                selectedIcon: Icons.mic_rounded,
                emphasized: true,
              ),
              _navDestination(
                label: 'You',
                icon: Icons.person_outline_rounded,
                selectedIcon: Icons.person_rounded,
                emphasized: false,
              ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  NavigationDestination _navDestination({
    required String label,
    required IconData icon,
    required IconData selectedIcon,
    required bool emphasized,
  }) {
    final double size = emphasized ? 30 : 24;
    const Color idleColor = AppColors.inkMuted;
    const Color activeColor = AppColors.accent;

    Widget iconWidget(IconData data, {required bool isSelected}) {
      return Semantics(
        label: label,
        button: true,
        selected: isSelected,
        child: Icon(
          data,
          size: size,
          color: isSelected ? activeColor : idleColor,
          weight: isSelected ? 700 : 400,
          fill: isSelected ? 1.0 : 0.0,
        ),
      );
    }

    return NavigationDestination(
      icon: iconWidget(icon, isSelected: false),
      selectedIcon: iconWidget(selectedIcon, isSelected: true),
      label: label,
    );
  }
}