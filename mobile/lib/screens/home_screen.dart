import 'package:flutter/material.dart';

import '../app_state.dart';
import 'account_screen.dart';
import 'progress_screen.dart';
import 'review_screen.dart';
import 'scenarios_screen.dart';
import 'talk_screen.dart';
import 'today_screen.dart';
import 'week_screen.dart';
import 'words_screen.dart';

class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key, required this.appState});

  final AppState appState;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('English Coach'),
        actions: [
          TextButton(
            onPressed: () async {
              await appState.api.logout();
              appState.signedOut();
            },
            child: const Text('Log out'),
          ),
        ],
      ),
      body: ListView(
        children: [
          ListTile(
            title: const Text('Today'),
            subtitle: const Text('Your plan for today'),
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute<void>(
                builder: (_) => TodayScreen(appState: appState),
              ),
            ),
          ),
          ListTile(
            title: const Text('Words'),
            subtitle: const Text('Vocabulary list'),
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute<void>(
                builder: (_) => WordsScreen(appState: appState),
              ),
            ),
          ),
          ListTile(
            title: const Text('Scenarios'),
            subtitle: const Text('Role-play conversations'),
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute<void>(
                builder: (_) => ScenariosScreen(appState: appState),
              ),
            ),
          ),
          ListTile(
            title: const Text('Weekly summary'),
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute<void>(
                builder: (_) => WeekScreen(appState: appState),
              ),
            ),
          ),
          ListTile(
            title: const Text('Conversation'),
            subtitle: const Text('Talk with the coach'),
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute<void>(
                builder: (_) => TalkScreen(appState: appState),
              ),
            ),
          ),
          ListTile(
            title: const Text('Review'),
            subtitle: const Text('Session review'),
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute<void>(
                builder: (_) => ReviewScreen(appState: appState),
              ),
            ),
          ),
          ListTile(
            title: const Text('Progress'),
            subtitle: const Text('Mastery and metrics'),
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute<void>(
                builder: (_) => ProgressScreen(appState: appState),
              ),
            ),
          ),
          ListTile(
            title: const Text('Account'),
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute<void>(
                builder: (_) => AccountScreen(appState: appState),
              ),
            ),
          ),
        ],
      ),
    );
  }
}