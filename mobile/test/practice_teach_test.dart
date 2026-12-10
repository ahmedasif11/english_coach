import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:english_coach_mobile/practice/practice_teach.dart';

void main() {
  testWidgets('Teach does not render incorrect or keyed examples', (tester) async {
    const sections = {
      'examples': {
        'correct': ['I went to the store.'],
        'incorrect': ['WRONG_EXAMPLE_SHOULD_NOT_SHOW'],
        'keyed': ['KEYED_ANSWER_SHOULD_NOT_SHOW'],
      },
      'explain': {'what': 'Use articles before nouns.'},
    };

    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: PracticeTeachBlock(
            sections: sections,
            cardReviewed: true,
          ),
        ),
      ),
    );

    expect(find.textContaining('I went to the store.'), findsOneWidget);
    expect(find.textContaining('WRONG_EXAMPLE_SHOULD_NOT_SHOW'), findsNothing);
    expect(find.textContaining('KEYED_ANSWER_SHOULD_NOT_SHOW'), findsNothing);
  });
}