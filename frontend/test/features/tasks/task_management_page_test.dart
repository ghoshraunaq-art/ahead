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

  testWidgets('authenticated task view creates and refreshes a real API task', (
    tester,
  ) async {
    var taskCreated = false;
    var taskStatus = 'pending';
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
        if (request.url.path == '/tasks/' && request.method == 'POST') {
          taskCreated = true;
          return http.Response(jsonEncode(_task(taskStatus)), 200);
        }
        if (request.url.path == '/tasks/10' && request.method == 'PATCH') {
          taskStatus =
              (jsonDecode(request.body) as Map<String, dynamic>)['status']
                  as String;
          return http.Response(jsonEncode(_task(taskStatus)), 200);
        }
        if (request.url.path == '/tasks/10/history') {
          return http.Response(
            jsonEncode([
              {
                'id': 1,
                'task_id': 10,
                'event_type': 'status_changed',
                'previous_status': 'pending',
                'new_status': 'completed',
                'previous_due_at': null,
                'new_due_at': null,
                'reason': null,
                'occurred_at': '2035-01-02T10:00:00Z',
              },
            ]),
            200,
          );
        }
        if (request.url.path == '/tasks/' && request.method == 'GET') {
          return http.Response(
            jsonEncode(taskCreated ? [_task(taskStatus)] : []),
            200,
          );
        }
        if (request.url.path == '/tasks/categories') {
          return http.Response('[]', 200);
        }
        if (request.url.path == '/tasks/analytics') {
          return http.Response(jsonEncode(_analytics(taskStatus)), 200);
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
      AheadApp(authController: authController, taskController: taskController),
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

    expect(find.text('Your tasks'), findsOneWidget);
    expect(find.textContaining('No tasks yet'), findsOneWidget);
    await tester.tap(find.text('New task'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextFormField).first, 'Plan the week');
    await tester.tap(find.text('Save task'));
    await tester.pumpAndSettle();

    expect(taskCreated, isTrue);
    expect(find.text('Plan the week'), findsOneWidget);
    final completeButton = find.byTooltip('Complete task');
    await tester.ensureVisible(completeButton);
    await tester.pumpAndSettle();
    await tester.tap(completeButton);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Complete task'));
    await tester.pumpAndSettle();
    expect(taskStatus, 'completed');
    expect(find.text('Plan the week'), findsNothing);
    await tester.tap(find.text('Completed'));
    await tester.pumpAndSettle();
    expect(find.text('Plan the week'), findsOneWidget);
    await tester.tap(find.byTooltip('More task actions'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('View history'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Status changed'), findsOneWidget);
    await tester.tap(find.text('Close'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Sign out'));
    await tester.pumpAndSettle();
    expect(taskController.tasks, isEmpty);
    expect(taskController.analytics, isNull);
    expect(find.text('Sign in to continue'), findsOneWidget);
  });
}

Map<String, Object?> _task(String status) => {
  'id': 10,
  'user_id': 1,
  'title': 'Plan the week',
  'description': null,
  'status': status,
  'priority': 'normal',
  'due_at': null,
  'estimated_duration_minutes': null,
  'created_at': '2035-01-01T00:00:00Z',
  'category_id': null,
  'original_due_at': null,
  'completed_at': status == 'completed' ? '2035-01-02T10:00:00Z' : null,
  'cancelled_at': null,
  'cancellation_reason': null,
  'deleted_at': null,
};

Map<String, Object?> _analytics(String status) => {
  'timezone': 'Asia/Kolkata',
  'as_of': '2035-01-01T00:00:00Z',
  'start_date': '2034-11-06',
  'end_date': '2035-01-01',
  'granularity': 'weekly',
  'total_tasks_created': 0,
  'active_tasks': status == 'completed' ? 0 : 1,
  'pending': status == 'pending' ? 1 : 0,
  'in_progress': 0,
  'completed': status == 'completed' ? 1 : 0,
  'cancelled': 0,
  'overdue': 0,
  'deleted': 0,
  'completion_percentage': status == 'completed' ? 100 : 0,
  'rescheduled_in_period': 0,
  'frequently_rescheduled_tasks': [],
  'categories': [],
  'history': [
    {
      'period_start': '2034-11-06',
      'created': 0,
      'completed': 0,
      'rescheduled': 0,
    },
  ],
};
