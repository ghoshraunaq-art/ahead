import 'dart:async';
import 'dart:convert';

import 'package:ahead/core/api/api_client.dart';
import 'package:ahead/features/tasks/application/task_controller.dart';
import 'package:ahead/features/tasks/data/task_repository.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  test(
    'a stale category load cannot overwrite categories created later',
    () async {
      final staleCategories = Completer<http.Response>();
      var categoryReads = 0;
      final api = ApiClient(
        baseUri: Uri.parse('https://api.example.test'),
        tokenProvider: () => 'test-token',
        httpClient: MockClient((request) async {
          if (request.url.path == '/tasks/categories' &&
              request.method == 'GET') {
            categoryReads += 1;
            if (categoryReads == 1) return staleCategories.future;
            return http.Response(jsonEncode([_category(7, 'Planning')]), 200);
          }
          if (request.url.path == '/tasks/categories' &&
              request.method == 'POST') {
            return http.Response(jsonEncode(_category(7, 'Planning')), 201);
          }
          if (request.url.path == '/tasks/' && request.method == 'GET') {
            return http.Response('[]', 200);
          }
          if (request.url.path == '/tasks/analytics') {
            return http.Response(jsonEncode(_analytics), 200);
          }
          return http.Response('Not found', 404);
        }),
      );
      final controller = TaskController(TaskRepository(api));
      addTearDown(controller.dispose);
      addTearDown(api.close);

      final initialLoad = controller.load();
      await _until(() => categoryReads == 1);
      expect(await controller.createCategory('Planning'), isTrue);
      expect(controller.categories.map((item) => item.id), [7]);

      staleCategories.complete(http.Response('[]', 200));
      await initialLoad;

      expect(controller.categories.map((item) => item.name), ['Planning']);
    },
  );

  test('an empty category response is a valid loaded state', () async {
    final api = ApiClient(
      baseUri: Uri.parse('https://api.example.test'),
      tokenProvider: () => 'test-token',
      httpClient: MockClient((request) async {
        if (request.url.path == '/tasks/categories') {
          return http.Response('[]', 200);
        }
        if (request.url.path == '/tasks/') return http.Response('[]', 200);
        if (request.url.path == '/tasks/analytics') {
          return http.Response(jsonEncode(_analytics), 200);
        }
        return http.Response('Not found', 404);
      }),
    );
    final controller = TaskController(TaskRepository(api));
    addTearDown(controller.dispose);
    addTearDown(api.close);

    await controller.load();

    expect(controller.categories, isEmpty);
    expect(controller.errorMessage, isNull);
    expect(controller.loading, isFalse);
  });

  test('category fetch failures surface an error and can be retried', () async {
    var failCategories = true;
    final api = ApiClient(
      baseUri: Uri.parse('https://api.example.test'),
      tokenProvider: () => 'test-token',
      httpClient: MockClient((request) async {
        if (request.url.path == '/tasks/categories') {
          return failCategories
              ? http.Response('{"detail":"Temporary failure"}', 503)
              : http.Response(jsonEncode([_category(7, 'Planning')]), 200);
        }
        if (request.url.path == '/tasks/') return http.Response('[]', 200);
        if (request.url.path == '/tasks/analytics') {
          return http.Response(jsonEncode(_analytics), 200);
        }
        return http.Response('Not found', 404);
      }),
    );
    final controller = TaskController(TaskRepository(api));
    addTearDown(controller.dispose);
    addTearDown(api.close);

    await controller.load();
    expect(controller.errorMessage, isNotNull);
    expect(controller.loading, isFalse);

    failCategories = false;
    await controller.load();
    expect(controller.errorMessage, isNull);
    expect(controller.categories.single.name, 'Planning');
  });
}

Future<void> _until(bool Function() condition) async {
  for (var i = 0; i < 100 && !condition(); i++) {
    await Future<void>.delayed(Duration.zero);
  }
  expect(condition(), isTrue, reason: 'Expected the request to start');
}

Map<String, Object?> _category(int id, String name) => {
  'id': id,
  'user_id': 1,
  'name': name,
  'created_at': '2035-01-01T00:00:00Z',
};

final Map<String, Object?> _analytics = {
  'timezone': 'UTC',
  'as_of': '2035-01-01T00:00:00Z',
  'start_date': '2034-11-06',
  'end_date': '2035-01-01',
  'granularity': 'weekly',
  'total_tasks_created': 0,
  'active_tasks': 0,
  'pending': 0,
  'in_progress': 0,
  'completed': 0,
  'cancelled': 0,
  'overdue': 0,
  'deleted': 0,
  'completion_percentage': 0,
  'rescheduled_in_period': 0,
  'frequently_rescheduled_tasks': [],
  'categories': [],
  'history': [],
};
