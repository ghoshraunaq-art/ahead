import 'dart:convert';

import 'package:ahead/core/api/api_client.dart';
import 'package:ahead/features/auth/application/auth_controller.dart';
import 'package:ahead/features/auth/data/auth_repository.dart';
import 'package:ahead/features/auth/domain/memory_session_store.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  test(
    'login loads the user with the bearer token and logout clears it',
    () async {
      final sessionStore = MemorySessionStore();
      final requests = <http.Request>[];
      final apiClient = ApiClient(
        baseUri: Uri.parse('https://api.example.test'),
        tokenProvider: () => sessionStore.accessToken,
        onUnauthorized: sessionStore.clear,
        httpClient: MockClient((request) async {
          requests.add(request);
          if (request.url.path == '/auth/login') {
            return http.Response(
              jsonEncode({'access_token': 'memory-token'}),
              200,
            );
          }
          return http.Response(
            jsonEncode({
              'id': 7,
              'name': 'Ahead User',
              'email': 'user@example.test',
              'timezone': 'Asia/Kolkata',
              'created_at': '2035-02-03T10:00:00+05:30',
            }),
            200,
          );
        }),
      );
      final repository = AuthRepository(
        apiClient: apiClient,
        sessionStore: sessionStore,
      );
      final controller = AuthController(
        repository: repository,
        sessionStore: sessionStore,
      );
      addTearDown(controller.dispose);
      addTearDown(apiClient.close);
      addTearDown(sessionStore.dispose);

      expect(
        await controller.login(
          email: ' user@example.test ',
          password: 'secret',
        ),
        isTrue,
      );
      expect(controller.user?.id, 7);
      expect(controller.user?.createdAt.isUtc, isTrue);
      expect(requests[0].headers.containsKey('Authorization'), isFalse);
      expect(requests[1].headers['Authorization'], 'Bearer memory-token');
      expect(sessionStore.accessToken, 'memory-token');

      controller.logout();

      expect(controller.user, isNull);
      expect(sessionStore.accessToken, isNull);
    },
  );

  test('invalid credentials are exposed as a safe sign-in error', () async {
    final sessionStore = MemorySessionStore();
    final apiClient = ApiClient(
      baseUri: Uri.parse('https://api.example.test'),
      tokenProvider: () => sessionStore.accessToken,
      httpClient: MockClient(
        (_) async =>
            http.Response('{"detail":"Incorrect email or password"}', 401),
      ),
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

    expect(
      await controller.login(email: 'user@example.test', password: 'bad'),
      isFalse,
    );
    expect(controller.user, isNull);
    expect(controller.errorMessage, 'Incorrect email or password');
    expect(sessionStore.accessToken, isNull);
  });

  test(
    'an expired protected session returns the app to signed-out state',
    () async {
      final sessionStore = MemorySessionStore();
      var authenticatedRequests = 0;
      final apiClient = ApiClient(
        baseUri: Uri.parse('https://api.example.test'),
        tokenProvider: () => sessionStore.accessToken,
        onUnauthorized: sessionStore.clear,
        httpClient: MockClient((request) async {
          if (request.url.path == '/auth/login') {
            return http.Response(
              jsonEncode({'access_token': 'existing-token'}),
              200,
            );
          }
          if (request.url.path == '/auth/me') {
            authenticatedRequests += 1;
            return http.Response(
              jsonEncode({
                'id': 3,
                'name': 'Current User',
                'email': 'current@example.test',
                'timezone': 'UTC',
                'created_at': '2035-01-01T00:00:00Z',
              }),
              200,
            );
          }
          return http.Response('{}', 401);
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

      expect(
        await controller.login(
          email: 'current@example.test',
          password: 'secret',
        ),
        isTrue,
      );
      expect(controller.user?.name, 'Current User');
      expect(sessionStore.accessToken, 'existing-token');

      await expectLater(apiClient.get('protected-resource'), throwsA(anything));

      expect(authenticatedRequests, 1);
      expect(sessionStore.accessToken, isNull);
      expect(controller.user, isNull);
    },
  );
}
