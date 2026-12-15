import 'package:flutter/material.dart';

import '../app_state.dart';
import '../widgets/console_scaffold.dart';

/// Legacy entry — signed-in root is [ConsoleScaffold] from [main.dart].
class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key, required this.appState});

  final AppState appState;

  @override
  Widget build(BuildContext context) {
    return ConsoleScaffold(appState: appState);
  }
}