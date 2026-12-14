import 'dart:convert';

import 'package:ahead/app/ahead_app.dart';
import 'package:ahead/core/api/api_client.dart';
import 'package:ahead/features/auth/application/auth_controller.dart';
import 'package:ahead/features/auth/data/auth_repository.dart';
import 'package:ahead/features/auth/domain/memory_session_store.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  testWidgets('sign-in routes to the shell and sign-out returns to sign-in', (
    tester,
  ) async {
    final sessionStore = MemorySessionStore();
    final apiClient = ApiClient(
      baseUri: Uri.parse('https://api.example.test'),
      tokenProvider: () => sessionStore.accessToken,
      onUnauthorized: sessionStore.clear,
      httpClient: MockClient((request) async {
        if (request.url.path == '/auth/login') {
          return http.Response(
            jsonEncode({'access_token': 'session-token'}),
            200,
          );
        }
        return http.Response(
          jsonEncode({
            'id': 2,
            'name': 'Test User',
            'email': 'test@example.test',
            'timezone': 'UTC',
            'created_at': '2035-01-01T00:00:00Z',
          }),
          200,
        );
      }),
    );
    final controller = AuthController(
      repository: AuthRepository(
        apiClient: apiClient,
        sessionStore: sessionStore,
      ),
      sessionStore: sessionStore,
    );
    addTearDown(controller.dispose);
    addTearDown(apiClient.close);
    addTearDown(sessionStore.dispose);

    await tester.pumpWidget(AheadApp(authController: controller));
    expect(find.text('Sign in to continue'), findsOneWidget);

    await tester.enterText(
      find.byKey(const Key('sign-in-email')),
      'test@example.test',
    );
    await tester.enterText(
      find.byKey(const Key('sign-in-password')),
      'safe-test-password',
    );
    await tester.tap(find.byKey(const Key('sign-in-submit')));
    await tester.pumpAndSettle();

    expect(find.text('Welcome, Test User'), findsOneWidget);
    await tester.tap(find.byKey(const Key('sign-out')));
    await tester.pumpAndSettle();
    expect(find.text('Sign in to continue'), findsOneWidget);
    expect(sessionStore.accessToken, isNull);
  });
}
