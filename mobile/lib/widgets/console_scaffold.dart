import 'package:flutter/material.dart';

import '../app_state.dart';
import '../screens/review_screen.dart';
import '../screens/talk_screen.dart';
import '../screens/today_screen.dart';
import '../theme/tokens.dart';

/// Signed-in shell: Today / Talk (centre) / Review bottom navigation.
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
      body: IndexedStack(
        index: _index,
        children: [
          TodayScreen(appState: widget.appState, embedded: true),
          TalkScreen(appState: widget.appState, embedded: true),
          ReviewScreen(appState: widget.appState, embedded: true),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        height: 64,
        backgroundColor: StudioTokens.panel,
        indicatorColor: StudioTokens.amber.withValues(alpha: 0.18),
        labelBehavior: NavigationDestinationLabelBehavior.alwaysShow,
        selectedIndex: _index,
        onDestinationSelected: (i) => setState(() => _index = i),
        destinations: [
          _dest('Today', Icons.wb_sunny_outlined, 0),
          _dest('Talk', Icons.mic, 1, emphasized: true),
          _dest('Review', Icons.rate_review_outlined, 2),
        ],
      ),
    );
  }

  NavigationDestination _dest(String label, IconData icon, int index, {bool emphasized = false}) {
    return NavigationDestination(
      icon: Semantics(
        label: label,
        button: true,
        child: Icon(icon, size: emphasized ? 26 : 22),
      ),
      label: label.toUpperCase(),
    );
  }
}