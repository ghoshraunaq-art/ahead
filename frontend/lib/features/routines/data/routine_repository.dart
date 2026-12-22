import '../../../core/api/api_client.dart';
import '../domain/routine.dart';
import '../domain/routine_occurrence.dart';

class RoutineRepository {
  const RoutineRepository(this.api);
  final ApiClient api;

  Future<List<RoutineRecord>> list() async {
    final response = await api.get('routines/');
    if (response is! List) {
      throw const FormatException('Invalid routines response');
    }
    return response
        .whereType<Map<String, dynamic>>()
        .map(RoutineRecord.fromJson)
        .toList();
  }

  Future<RoutineRecord> create({
    required String title,
    required List<int> weekdays,
    required String startTime,
    String? endTime,
    required String timezone,
    String? description,
    String recurrenceRule = 'weekly',
    String? startDate,
    String? endDate,
  }) async {
    final response = await api.post(
      'routines/',
      body: {
        'title': title,
        'weekdays': weekdays,
        'start_time': startTime,
        'end_time': endTime,
        'timezone': timezone,
        'description': description,
        'recurrence_rule': recurrenceRule,
        'start_date': startDate,
        'end_date': endDate,
      },
    );
    return RoutineRecord.fromJson(_object(response));
  }

  Future<List<RoutineOccurrenceRecord>> listOccurrences({
    required String startDate,
    required String endDate,
  }) async {
    final response = await api.get(
      'routine-occurrences/',
      queryParameters: {'start_date': startDate, 'end_date': endDate},
    );
    if (response is! List) {
      throw const FormatException('Invalid routine occurrences response');
    }
    return response
        .whereType<Map<String, dynamic>>()
        .map(RoutineOccurrenceRecord.fromJson)
        .toList();
  }

  Future<void> generateOccurrences({
    required String startDate,
    required String endDate,
  }) async {
    final response = await api.post(
      'routine-occurrences/generate',
      body: {'start_date': startDate, 'end_date': endDate},
    );
    if (response is! List) {
      throw const FormatException('Invalid generated occurrences response');
    }
  }

  Future<RoutineOccurrenceRecord> updateOccurrence(
    int id,
    Map<String, Object?> values,
  ) async {
    final response = await api.patch('routine-occurrences/$id', body: values);
    return RoutineOccurrenceRecord.fromJson(_object(response));
  }

  Future<RoutineRecord> update(int id, Map<String, Object?> values) async {
    return RoutineRecord.fromJson(
      _object(await api.patch('routines/$id', body: values)),
    );
  }

  Future<void> delete(int id) async {
    await api.delete('routines/$id');
  }

  static Map<String, dynamic> _object(Object? value) =>
      value is Map<String, dynamic>
      ? value
      : (throw const FormatException('Invalid routine response'));
}
