import 'dart:async';
import 'dart:convert';

import 'package:ahead/app/app_config.dart';
import 'package:ahead/core/api/api_client.dart';
import 'package:ahead/core/api/api_exception.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  group('AppConfig', () {
    test('normalizes an API base URL for endpoint resolution', () {
      final config = AppConfig(apiBaseUrl: 'https://api.example.test/v1');

      expect(config.apiBaseUri.toString(), 'https://api.example.test/v1/');
    });

    test('rejects invalid or credentialed API base URLs', () {
      expect(
        () => AppConfig(apiBaseUrl: 'file:///tmp/api'),
        throwsArgumentError,
      );
      expect(
        () => AppConfig(apiBaseUrl: 'https://user:secret@example.test'),
        throwsArgumentError,
      );
    });
  });

  test('sends JSON and attaches the in-memory bearer token', () async {
    http.Request? captured;
    final client = ApiClient(
      baseUri: Uri.parse('https://api.example.test/v1'),
      tokenProvider: () => 'test-token',
      httpClient: MockClient((request) async {
        captured = request;
        return http.Response('{"created":true}', 201);
      }),
    );
    addTearDown(client.close);

    final response = await client.post(
      'tasks/',
      body: {'title': 'Read a book'},
    );

    expect(captured!.url.path, '/v1/tasks/');
    expect(captured!.headers['Authorization'], 'Bearer test-token');
    expect(captured!.headers['Content-Type'], 'application/json');
    expect(jsonDecode(captured!.body), {'title': 'Read a book'});
    expect(response, {'created': true});
  });

  test('does not add an authorization header when signed out', () async {
    http.Request? captured;
    final client = ApiClient(
      baseUri: Uri.parse('http://localhost:8000'),
      tokenProvider: () => null,
      httpClient: MockClient((request) async {
        captured = request;
        return http.Response('{"access_token":"token"}', 200);
      }),
    );
    addTearDown(client.close);

    await client.post('auth/login', body: {'email': 'user@example.test'});

    expect(captured!.headers.containsKey('Authorization'), isFalse);
  });

  test('maps FastAPI validation details to field errors', () async {
    final client = ApiClient(
      baseUri: Uri.parse('https://api.example.test'),
      tokenProvider: () => null,
      httpClient: MockClient(
        (_) async => http.Response(
          '{"detail":[{"loc":["body","title"],"msg":"Field required","type":"missing"}]}',
          422,
        ),
      ),
    );
    addTearDown(client.close);

    await expectLater(
      client.post('tasks/'),
      throwsA(
        isA<ApiException>()
            .having((error) => error.statusCode, 'statusCode', 422)
            .having(
              (error) => error.validationErrors.single.field,
              'field',
              'title',
            ),
      ),
    );
  });

  test('does not surface unhandled server response bodies', () async {
    final client = ApiClient(
      baseUri: Uri.parse('https://api.example.test'),
      tokenProvider: () => null,
      httpClient: MockClient(
        (_) async => http.Response('database password must not be shown', 500),
      ),
    );
    addTearDown(client.close);

    await expectLater(
      client.get('planning/overview'),
      throwsA(
        isA<ApiException>()
            .having((error) => error.statusCode, 'statusCode', 500)
            .having(
              (error) => error.message,
              'message',
              'The server could not complete the request.',
            ),
      ),
    );
  });

  test('clears session state on an unauthorized response', () async {
    var cleared = false;
    final client = ApiClient(
      baseUri: Uri.parse('https://api.example.test'),
      tokenProvider: () => 'expired-token',
      onUnauthorized: () => cleared = true,
      httpClient: MockClient(
        (_) async => http.Response('{"detail":"Unauthorized"}', 401),
      ),
    );
    addTearDown(client.close);

    await expectLater(client.get('auth/me'), throwsA(isA<ApiException>()));

    expect(cleared, isTrue);
  });

  test('turns transport timeouts into a user-safe network error', () async {
    final neverCompletes = Completer<http.Response>();
    final client = ApiClient(
      baseUri: Uri.parse('https://api.example.test'),
      tokenProvider: () => null,
      timeout: const Duration(milliseconds: 10),
      httpClient: MockClient((_) => neverCompletes.future),
    );
    addTearDown(client.close);

    await expectLater(
      client.get('tasks/'),
      throwsA(
        isA<ApiException>().having(
          (error) => error.isNetworkError,
          'isNetworkError',
          isTrue,
        ),
      ),
    );
  });
}
