import '../../../core/api/api_client.dart';
import '../../../core/api/api_exception.dart';
import '../domain/assistant.dart';

class AssistantRepository {
  const AssistantRepository(this.apiClient);

  final ApiClient apiClient;

  Future<String> createConversation() async {
    final response = await apiClient.post('assistant/conversations');
    final body = _object(response);
    final id = body['conversation_id'];
    if (id is! String || id.isEmpty) {
      throw const FormatException('Invalid conversation');
    }
    return id;
  }

  Future<AssistantDraft> intake({
    required String message,
    String? conversationId,
  }) async {
    final body = <String, Object?>{'message': message};
    if (conversationId != null) {
      body['conversation_id'] = conversationId;
    }
    final response = await apiClient.post('assistant/intake', body: body);
    return AssistantDraft.fromJson(_object(response));
  }

  Future<AssistantDraft> editDraft({
    required String conversationId,
    required List<AssistantDraftItem> items,
  }) async {
    final response = await apiClient.patch(
      'assistant/conversations/$conversationId/draft',
      body: {'items': items.map((item) => item.toJson()).toList()},
    );
    return AssistantDraft.fromJson(_object(response));
  }

  Future<AssistantConfirmationResult> confirm({
    required List<AssistantDraftItem> items,
    required String conversationId,
  }) async {
    final tasks = items
        .where((item) => item.kind == 'task')
        .map(
          (item) => {
            'title': item.title,
            'priority': item.priority,
            'due_at': item.dueAt?.toUtc().toIso8601String(),
          },
        );
    final events = items
        .where((item) => item.kind == 'event' && item.startsAt != null)
        .map(
          (item) => {
            'title': item.title,
            'starts_at': item.startsAt!.toUtc().toIso8601String(),
            'ends_at': item.endsAt?.toUtc().toIso8601String(),
          },
        );
    final routines = items
        .where((item) => item.kind == 'routine')
        .map(
          (item) => {
            'title': item.title,
            'description': item.source.isEmpty ? null : item.source,
            'recurrence_rule': item.recurrence ?? 'weekly',
            'weekdays': item.weekdays,
            'start_time': item.startTime,
            'end_time': item.endTime,
            'timezone': item.timezone ?? 'UTC',
          },
        )
        .toList();
    final response = await apiClient.post(
      'assistant/confirm',
      body: {
        'confirmed': true,
        'conversation_id': conversationId,
        'items': tasks.toList(),
        'events': events.toList(),
        'routines': routines,
      },
    );
    return AssistantConfirmationResult.fromJson(_object(response));
  }

  static Map<String, dynamic> _object(Object? value) {
    if (value is Map<String, dynamic>) return value;
    throw const ApiException(
      message: 'The assistant returned an invalid response.',
    );
  }
}
