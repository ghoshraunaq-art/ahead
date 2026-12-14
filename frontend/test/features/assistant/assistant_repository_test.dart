import 'dart:convert';

import 'package:ahead/core/api/api_client.dart';
import 'package:ahead/features/assistant/data/assistant_repository.dart';
import 'package:ahead/features/assistant/domain/assistant.dart';
import 'package:ahead/features/assistant/application/assistant_controller.dart';
import 'package:ahead/features/assistant/presentation/assistant_page.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';

void main() {
  test('intake parses paragraph drafts and conversation id', () async {
    final api = ApiClient(
      baseUri: Uri.parse('https://api.example.test'),
      tokenProvider: () => 'token',
      httpClient: MockClient((request) async {
        expect(request.method, 'POST');
        expect(request.url.path, '/assistant/intake');
        return http.Response(
          jsonEncode({
            'conversation_id': 'conversation-1',
            'items': [
              {
                'kind': 'event',
                'title': 'Design review',
                'priority': 'normal',
                'starts_at': '2035-01-01T09:00:00Z',
                'ends_at': '2035-01-01T10:00:00Z',
                'due_at': null,
                'recurrence': null,
                'clarification': null,
                'source': 'Design review tomorrow',
              },
            ],
            'clarifications': [],
            'requires_confirmation': true,
          }),
          200,
        );
      }),
    );
    addTearDown(api.close);

    final draft = await AssistantRepository(api).intake(
      message: 'Design review tomorrow',
      conversationId: 'conversation-1',
    );

    expect(draft.conversationId, 'conversation-1');
    expect(draft.items.single.kind, 'event');
    expect(draft.items.single.title, 'Design review');
  });

  test('confirmation sends tasks and events separately', () async {
    final api = ApiClient(
      baseUri: Uri.parse('https://api.example.test'),
      tokenProvider: () => 'token',
      httpClient: MockClient((request) async {
        final body = jsonDecode(request.body) as Map<String, dynamic>;
        expect(body['confirmed'], true);
        expect((body['items'] as List).single['title'], 'Write brief');
        expect((body['events'] as List).single['title'], 'Review meeting');
        return http.Response(
          '{"created_tasks": [{"id": 1}], "created_events": [{"id": 2}], "pending_routines": []}',
          201,
        );
      }),
    );
    addTearDown(api.close);

    final result = await AssistantRepository(api).confirm(
      conversationId: 'conversation-1',
      items: [
        AssistantDraftItem(
          kind: 'task',
          title: 'Write brief',
          priority: 'high',
        ),
        AssistantDraftItem(
          kind: 'event',
          title: 'Review meeting',
          priority: 'normal',
          startsAt: DateTime.utc(2035, 1, 1, 9),
        ),
      ],
    );

    expect(result.createdTaskCount, 1);
    expect(result.createdEventCount, 1);
  });

  testWidgets('assistant page sends a message and renders the draft', (
    tester,
  ) async {
    var edited = false;
    var confirmed = false;
    final api = ApiClient(
      baseUri: Uri.parse('https://api.example.test'),
      tokenProvider: () => 'token',
      httpClient: MockClient((request) async {
        if (request.url.path == '/assistant/conversations') {
          return http.Response(
            '{"conversation_id":"conversation-1","owner_id":1}',
            200,
          );
        }
        if (request.url.path.contains('/draft')) {
          edited = true;
          return http.Response(
            '{"conversation_id":"conversation-1","items":[{"kind":"task","title":"Updated week plan","priority":"normal","due_at":null,"starts_at":null,"ends_at":null,"recurrence":null,"clarification":null,"source":""}],"clarifications":["Please confirm the date"],"requires_confirmation":true}',
            200,
          );
        }
        if (request.url.path == '/assistant/confirm') {
          confirmed = true;
          return http.Response(
            '{"created_tasks":[{"id":1}],"created_events":[],"pending_routines":[]}',
            201,
          );
        }
        return http.Response(
          '{"conversation_id":"conversation-1","items":[{"kind":"task","title":"Plan the week","priority":"normal","due_at":null,"starts_at":null,"ends_at":null,"recurrence":null,"clarification":"Choose a date","source":"Plan the week"},{"kind":"event","title":"Review meeting","priority":"normal","due_at":null,"starts_at":"2035-01-01T09:00:00Z","ends_at":null,"recurrence":null,"clarification":null,"source":"Review meeting"}],"clarifications":["Choose a date"],"requires_confirmation":true}',
          200,
        );
      }),
    );
    final controller = AssistantController(AssistantRepository(api));
    addTearDown(controller.dispose);
    addTearDown(api.close);

    await tester.pumpWidget(
      MaterialApp(home: AssistantPage(controller: controller)),
    );
    await tester.enterText(find.byType(TextField), 'Plan the week');
    await tester.tap(find.byTooltip('Send message'));
    await tester.pumpAndSettle();

    expect(find.text('Plan the week'), findsWidgets);
    expect(find.text('Review meeting'), findsOneWidget);
    expect(find.text('Choose a date'), findsWidgets);
    expect(find.text('Review this draft'), findsOneWidget);
    await tester.tap(find.byIcon(Icons.edit_outlined).first);
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField).last, 'Updated week plan');
    await tester.tap(find.text('Save'));
    await tester.pumpAndSettle();
    expect(edited, isTrue);
    expect(find.text('Updated week plan'), findsOneWidget);
    await tester.tap(find.text('Confirm and save'));
    await tester.pumpAndSettle();
    expect(confirmed, isTrue);
    expect(find.textContaining('Saved 1 task(s)'), findsOneWidget);
  });

  test(
    'assistant controller exposes API errors and clears on logout',
    () async {
      final api = ApiClient(
        baseUri: Uri.parse('https://api.example.test'),
        tokenProvider: () => 'token',
        httpClient: MockClient(
          (_) async => http.Response('{"detail":"Expired"}', 401),
        ),
      );
      final controller = AssistantController(AssistantRepository(api));
      addTearDown(controller.dispose);
      addTearDown(api.close);

      await controller.send('Plan the week');
      expect(controller.errorMessage, isNotNull);
      expect(controller.messages, isNotEmpty);
      controller.clearForLogout();
      expect(controller.messages, isEmpty);
      expect(controller.conversationId, isNull);
      expect(controller.draft, isNull);
    },
  );

  test('failed draft edits do not mutate the current draft', () async {
    final api = ApiClient(
      baseUri: Uri.parse('https://api.example.test'),
      tokenProvider: () => 'token',
      httpClient: MockClient((request) async {
        if (request.url.path == '/assistant/conversations') {
          return http.Response('{"conversation_id":"conversation-1"}', 200);
        }
        if (request.url.path == '/assistant/intake') {
          return http.Response(
            '{"conversation_id":"conversation-1","items":[{"kind":"task","title":"Original","priority":"normal"}],"clarifications":[],"requires_confirmation":true}',
            200,
          );
        }
        return http.Response('{"detail":"Unavailable"}', 503);
      }),
    );
    final controller = AssistantController(AssistantRepository(api));
    addTearDown(controller.dispose);
    addTearDown(api.close);

    await controller.send('Original');
    expect(await controller.editItem(0, 'Changed'), isFalse);
    expect(controller.draft!.items.single.title, 'Original');
  });
}
