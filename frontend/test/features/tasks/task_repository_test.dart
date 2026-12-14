import 'dart:convert';

import 'package:ahead/core/api/api_client.dart';
import 'package:ahead/features/tasks/data/task_repository.dart';
import 'package:ahead/features/tasks/domain/task.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  test('parses the backend category response', () async {
    final client = ApiClient(
      baseUri: Uri.parse('https://api.example.test'),
      tokenProvider: () => 'access-token',
      httpClient: MockClient((request) async {
        expect(request.url.path, '/tasks/categories');
        expect(request.headers['Authorization'], 'Bearer access-token');
        return http.Response(
          jsonEncode([
            {
              'id': 23,
              'user_id': 4,
              'name': 'Planning',
              'created_at': '2035-01-03T10:00:00Z',
            },
          ]),
          200,
        );
      }),
    );
    addTearDown(client.close);

    final categories = await TaskRepository(client).listCategories();

    expect(categories, hasLength(1));
    expect(categories.single.id, 23);
    expect(categories.single.name, 'Planning');
  });

  test('maps existing task fields and preserves nullable deadline', () async {
    final apiClient = ApiClient(
      baseUri: Uri.parse('https://api.example.test'),
      tokenProvider: () => 'access-token',
      httpClient: MockClient((request) async {
        expect(request.url.path, '/tasks/');
        expect(request.headers['Authorization'], 'Bearer access-token');
        return http.Response(
          jsonEncode([
            {
              'id': 9,
              'user_id': 4,
              'title': 'Review roadmap',
              'description': null,
              'status': 'in_progress',
              'priority': 'high',
              'due_at': null,
              'estimated_duration_minutes': 30,
              'created_at': '2035-01-03T10:00:00Z',
            },
          ]),
          200,
        );
      }),
    );
    addTearDown(apiClient.close);

    final tasks = await TaskRepository(apiClient).listTasks();

    expect(tasks, hasLength(1));
    expect(tasks.single.status, TaskStatus.inProgress);
    expect(tasks.single.priority, TaskPriority.high);
    expect(tasks.single.dueAt, isNull);
    expect(tasks.single.estimatedDurationMinutes, 30);
    expect(tasks.single.toJson()['status'], 'in_progress');
  });

  test('rejects a task response with a naive timestamp', () {
    expect(
      () => TaskRecord.fromJson({
        'id': 1,
        'user_id': 1,
        'title': 'Task',
        'description': null,
        'status': 'pending',
        'priority': 'normal',
        'due_at': null,
        'estimated_duration_minutes': null,
        'created_at': '2035-01-03T10:00:00',
      }),
      throwsFormatException,
    );
  });

  test(
    'creates tasks with only writable fields and records rescheduling',
    () async {
      final requests = <http.Request>[];
      final client = ApiClient(
        baseUri: Uri.parse('https://api.example.test'),
        tokenProvider: () => 'access-token',
        httpClient: MockClient((request) async {
          requests.add(request);
          return http.Response(
            jsonEncode({
              'id': 12,
              'user_id': 4,
              'title': 'Write tests',
              'description': null,
              'status': 'pending',
              'priority': 'normal',
              'due_at': '2035-01-03T10:00:00Z',
              'estimated_duration_minutes': 30,
              'created_at': '2035-01-01T10:00:00Z',
              'category_id': 2,
              'original_due_at': '2035-01-03T10:00:00Z',
              'completed_at': null,
              'cancelled_at': null,
              'cancellation_reason': null,
              'deleted_at': null,
            }),
            200,
          );
        }),
      );
      addTearDown(client.close);

      final task = await TaskRepository(client).createTask(
        title: 'Write tests',
        categoryId: 2,
        dueAt: DateTime.utc(2035, 1, 3, 10),
      );

      expect(task.categoryId, 2);
      expect(requests.single.url.path, '/tasks/');
      expect(requests.single.headers['Authorization'], 'Bearer access-token');
      final body = jsonDecode(requests.single.body) as Map<String, dynamic>;
      expect(body['user_id'], isNull);
      expect(body['title'], 'Write tests');
      expect(body['category_id'], 2);
      expect(body['due_at'], '2035-01-03T10:00:00.000Z');
    },
  );

  test(
    'turns malformed successful task payloads into a safe API error',
    () async {
      final client = ApiClient(
        baseUri: Uri.parse('https://api.example.test'),
        tokenProvider: () => null,
        httpClient: MockClient((_) async => http.Response('[42]', 200)),
      );
      addTearDown(client.close);
      await expectLater(
        TaskRepository(client).listTasks(),
        throwsA(isA<Exception>()),
      );
    },
  );
}
