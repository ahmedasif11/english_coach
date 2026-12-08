import 'package:flutter_test/flutter_test.dart';
import 'package:english_coach_api/api_v1.dart';

void main() {
  test('path constants come from generated library', () {
    expect(pathAuthGoogle, '/api/v1/auth/google');
    expect(pathMe, '/api/v1/me');
    expect(pathSessionsSession_idReview, contains('{session_id}'));
  });
}