import 'dart:convert';

import 'package:ahead/core/api/api_client.dart';
import 'package:ahead/features/events/data/event_repository.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  test('maps point events without inventing an end time', () async {
    final apiClient = ApiClient(
      baseUri: Uri.parse('https://api.example.test'),
      tokenProvider: () => null,
      httpClient: MockClient((request) async {
        expect(request.url.path, '/events/');
        return http.Response(
          jsonEncode([
            {
              'id': 12,
              'user_id': 4,
              'title': 'Deadline',
              'description': null,
              'starts_at': '2035-01-03T11:00:00+01:00',
              'ends_at': null,
              'created_at': '2035-01-01T10:00:00Z',
            },
          ]),
          200,
        );
      }),
    );
    addTearDown(apiClient.close);

    final events = await EventRepository(apiClient).listEvents();

    expect(events.single.startsAt, DateTime.utc(2035, 1, 3, 10));
    expect(events.single.endsAt, isNull);
  });
}
