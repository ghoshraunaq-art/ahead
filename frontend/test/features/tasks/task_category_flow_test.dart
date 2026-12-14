import 'dart:convert';

import 'package:ahead/app/ahead_app.dart';
import 'package:ahead/core/api/api_client.dart';
import 'package:ahead/core/time/user_timezone.dart';
import 'package:ahead/features/auth/application/auth_controller.dart';
import 'package:ahead/features/auth/data/auth_repository.dart';
import 'package:ahead/features/auth/domain/memory_session_store.dart';
import 'package:ahead/features/tasks/application/task_controller.dart';
import 'package:ahead/features/tasks/data/task_repository.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  setUpAll(initializeUserTimezoneDatabase);

  testWidgets(
    'new categories are selectable and task category changes are persisted',
    (tester) async {
      final categories = <Map<String, Object?>>[];
      final taskRequests = <Map<String, dynamic>>[];
      Map<String, Object?>? savedTask;
      var nextCategoryId = 1;
      final session = MemorySessionStore();
      final api = ApiClient(
        baseUri: Uri.parse('https://api.example.test'),
        tokenProvider: () => session.accessToken,
        onUnauthorized: session.clear,
        httpClient: MockClient((request) async {
          if (request.url.path == '/auth/login') {
            return http.Response('{"access_token":"token"}', 200);
          }
          if (request.url.path == '/auth/me') {
            return http.Response(
              jsonEncode({
                'id': 1,
                'name': 'Ahead User',
                'email': 'user@example.test',
                'timezone': 'Asia/Kolkata',
                'created_at': '2035-01-01T00:00:00Z',
              }),
              200,
            );
          }
          if (request.url.path == '/tasks/categories' &&
              request.method == 'GET') {
            return http.Response(jsonEncode(categories), 200);
          }
          if (request.url.path == '/tasks/categories' &&
              request.method == 'POST') {
            final body = jsonDecode(request.body) as Map<String, dynamic>;
            final category = _category(
              nextCategoryId++,
              body['name'] as String,
            );
            categories.add(category);
            return http.Response(jsonEncode(category), 201);
          }
          if (request.url.path == '/tasks/' && request.method == 'GET') {
            return http.Response(
              jsonEncode(savedTask == null ? [] : [savedTask]),
              200,
            );
          }
          if (request.url.path == '/tasks/' && request.method == 'POST') {
            final body = jsonDecode(request.body) as Map<String, dynamic>;
            taskRequests.add(body);
            savedTask = _task(body);
            return http.Response(jsonEncode(savedTask), 201);
          }
          if (request.url.path == '/tasks/10' && request.method == 'PATCH') {
            final body = jsonDecode(request.body) as Map<String, dynamic>;
            taskRequests.add(body);
            savedTask = {...?savedTask, ...body};
            return http.Response(jsonEncode(savedTask), 200);
          }
          if (request.url.path == '/tasks/analytics') {
            return http.Response(jsonEncode(_analytics), 200);
          }
          return http.Response('Not found', 404);
        }),
      );
      final authController = AuthController(
        repository: AuthRepository(apiClient: api, sessionStore: session),
        sessionStore: session,
      );
      final taskController = TaskController(TaskRepository(api));
      addTearDown(authController.dispose);
      addTearDown(taskController.dispose);
      addTearDown(api.close);
      addTearDown(session.dispose);

      await tester.pumpWidget(
        AheadApp(
          authController: authController,
          taskController: taskController,
        ),
      );
      await tester.enterText(
        find.byKey(const Key('sign-in-email')),
        'user@example.test',
      );
      await tester.enterText(
        find.byKey(const Key('sign-in-password')),
        'password',
      );
      await tester.tap(find.byKey(const Key('sign-in-submit')));
      await tester.pumpAndSettle();

      await tester.tap(find.text('New task'));
      await tester.pumpAndSettle();
      await tester.tap(find.byType(DropdownButtonFormField<int?>));
      await tester.pumpAndSettle();
      expect(find.text('Uncategorized'), findsWidgets);
      await tester.tap(find.text('Uncategorized').last);
      await tester.pumpAndSettle();
      await tester.tap(find.text('Cancel'));
      await tester.pumpAndSettle();

      await tester.tap(find.text('Categories'));
      await tester.pumpAndSettle();
      await _createCategory(tester, 'Planning');
      expect(taskController.categories.map((item) => item.name), ['Planning']);
      expect(taskController.errorMessage, isNull);
      await _createCategory(tester, 'Personal');
      expect(
        taskController.categories.map((item) => item.name).toList()..sort(),
        ['Personal', 'Planning'],
      );
      await tester.tap(find.text('Done'));
      await tester.pumpAndSettle();

      await tester.tap(find.text('New task'));
      await tester.pumpAndSettle();
      await tester.enterText(
        find.byType(TextFormField).first,
        'Review roadmap',
      );
      await tester.tap(find.byType(DropdownButtonFormField<int?>));
      await tester.pumpAndSettle();
      expect(find.text('Planning'), findsOneWidget);
      await tester.tap(find.text('Planning').last);
      await tester.pumpAndSettle();
      await tester.tap(find.text('Save task'));
      await tester.pumpAndSettle();

      expect(taskRequests.first['category_id'], 1);
      expect(savedTask?['category_id'], 1);
      expect(find.text('Planning'), findsOneWidget);

      final editButton = find.byTooltip('Edit task');
      await tester.ensureVisible(editButton);
      await tester.pumpAndSettle();
      await tester.tap(editButton);
      await tester.pumpAndSettle();
      await tester.tap(find.byType(DropdownButtonFormField<int?>));
      await tester.pumpAndSettle();
      expect(find.text('Personal'), findsOneWidget);
      await tester.tap(find.text('Personal').last);
      await tester.pumpAndSettle();
      await tester.tap(find.text('Save task'));
      await tester.pumpAndSettle();

      expect(taskRequests.last['category_id'], 2);
      expect(savedTask?['category_id'], 2);
      expect(find.text('Personal'), findsOneWidget);
    },
  );
}

Future<void> _createCategory(WidgetTester tester, String name) async {
  await tester.tap(find.text('New category'));
  await tester.pumpAndSettle();
  await tester.enterText(find.byType(TextField).last, name);
  await tester.tap(find.text('Save'));
  await tester.pumpAndSettle();
}

Map<String, Object?> _category(int id, String name) => {
  'id': id,
  'user_id': 1,
  'name': name,
  'created_at': '2035-01-01T00:00:00Z',
};

Map<String, Object?> _task(Map<String, dynamic> body) => {
  'id': 10,
  'user_id': 1,
  'title': body['title'],
  'description': body['description'],
  'status': 'pending',
  'priority': body['priority'] ?? 'normal',
  'due_at': body['due_at'],
  'estimated_duration_minutes': body['estimated_duration_minutes'],
  'created_at': '2035-01-01T00:00:00Z',
  'category_id': body['category_id'],
  'original_due_at': null,
  'completed_at': null,
  'cancelled_at': null,
  'cancellation_reason': null,
  'deleted_at': null,
};

final Map<String, Object?> _analytics = {
  'timezone': 'Asia/Kolkata',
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
