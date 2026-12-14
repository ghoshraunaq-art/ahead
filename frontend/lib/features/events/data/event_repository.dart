import '../../../core/api/api_client.dart';
import '../../../core/api/api_exception.dart';
import '../domain/event.dart';

class EventRepository {
  const EventRepository(this.apiClient);

  final ApiClient apiClient;

  Future<List<EventRecord>> listEvents() async {
    final response = await apiClient.get('events/');
    if (response is! List) {
      throw const ApiException(
        message: 'The server returned an invalid event list.',
      );
    }
    return response
        .map((item) => EventRecord.fromJson(item as Map<String, dynamic>))
        .toList(growable: false);
  }
}
