import 'package:flutter/material.dart';

import '../theme/tokens.dart';

class SessionStatusUi {
  const SessionStatusUi({
    required this.label,
    required this.icon,
    required this.color,
    required this.background,
  });

  final String label;
  final IconData icon;
  final Color color;
  final Color background;
}

/// Maps API session status strings to History row labels and colours.
SessionStatusUi sessionStatusUi(String status) {
  final s = status.toLowerCase();
  if (s.contains('fail') || s == 'cancelled' || s == 'canceled') {
    return const SessionStatusUi(
      label: 'Failed',
      icon: Icons.error_outline,
      color: StatusColors.error,
      background: StatusColors.error,
    );
  }
  if (s == 'analyzing' || s == 'pending' || s == 'running') {
    return const SessionStatusUi(
      label: 'Analysing',
      icon: Icons.hourglass_top_outlined,
      color: StatusColors.info,
      background: StatusColors.info,
    );
  }
  if (s == 'analyzed' ||
      s.contains('complete') ||
      s == 'ready' ||
      s == 'done') {
    return const SessionStatusUi(
      label: 'Complete',
      icon: Icons.check_circle_outline,
      color: StatusColors.positive,
      background: StatusColors.positive,
    );
  }
  if (s == 'active') {
    return const SessionStatusUi(
      label: 'Active',
      icon: Icons.play_circle_outline,
      color: StatusColors.info,
      background: StatusColors.info,
    );
  }
  if (s == 'ended') {
    return const SessionStatusUi(
      label: 'Ended',
      icon: Icons.stop_circle_outlined,
      color: StatusColors.info,
      background: StatusColors.info,
    );
  }
  final display = status.isEmpty ? 'Unknown' : status;
  return SessionStatusUi(
    label: display[0].toUpperCase() + display.substring(1),
    icon: Icons.info_outline,
    color: StatusColors.info,
    background: StatusColors.info,
  );
}