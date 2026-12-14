import '../../../core/api/api_client.dart';
import '../domain/routine.dart';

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
  }) async {
    final response = await api.post(
      'routines/',
      body: {
        'title': title,
        'weekdays': weekdays,
        'start_time': startTime,
        'end_time': endTime,
        'timezone': timezone,
      },
    );
    return RoutineRecord.fromJson(_object(response));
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
