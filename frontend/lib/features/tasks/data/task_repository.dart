import '../../../core/api/api_client.dart';
import '../../../core/api/api_exception.dart';
import '../domain/task.dart';
import '../domain/task_analytics.dart';
import '../domain/task_category.dart';

class TaskRepository {
  const TaskRepository(this.apiClient);

  final ApiClient apiClient;

  Future<List<TaskRecord>> listTasks() async => _parse(() async {
    final response = await apiClient.get('tasks/');
    if (response is! List) throw const FormatException('Expected a task list');
    return response
        .map((item) => TaskRecord.fromJson(_object(item)))
        .toList(growable: false);
  });

  Future<List<TaskCategory>> listCategories() async => _parse(() async {
    final response = await apiClient.get('tasks/categories');
    if (response is! List) {
      throw const FormatException('Expected a category list');
    }
    return response
        .map((item) => TaskCategory.fromJson(_object(item)))
        .toList(growable: false);
  });

  Future<TaskRecord> createTask({
    required String title,
    String? description,
    int? categoryId,
    String priority = 'normal',
    DateTime? dueAt,
    int? estimatedDurationMinutes,
  }) => _taskMutation(
    apiClient.post(
      'tasks/',
      body: {
        'title': title.trim(),
        'description': _trimOrNull(description),
        'category_id': categoryId,
        'priority': priority,
        'due_at': dueAt?.toUtc().toIso8601String(),
        'estimated_duration_minutes': estimatedDurationMinutes,
      },
    ),
  );

  Future<TaskRecord> updateTask(
    int taskId, {
    required String title,
    String? description,
    int? categoryId,
    String priority = 'normal',
    DateTime? dueAt,
    String? rescheduleReason,
  }) => _taskMutation(
    apiClient.patch(
      'tasks/$taskId',
      body: {
        'title': title.trim(),
        'description': _trimOrNull(description),
        'category_id': categoryId,
        'priority': priority,
        'due_at': dueAt?.toUtc().toIso8601String(),
        'reschedule_reason': _trimOrNull(rescheduleReason),
      },
    ),
  );

  Future<TaskRecord> setStatus(
    int taskId,
    String status, {
    String? cancellationReason,
  }) => _taskMutation(
    apiClient.patch(
      'tasks/$taskId',
      body: {'status': status, 'cancellation_reason': cancellationReason},
    ),
  );

  Future<TaskRecord> rescheduleTask(
    int taskId, {
    required DateTime? dueAt,
    String? reason,
  }) => _taskMutation(
    apiClient.post(
      'tasks/$taskId/reschedule',
      body: {
        'due_at': dueAt?.toUtc().toIso8601String(),
        'reason': _trimOrNull(reason),
      },
    ),
  );

  Future<void> deleteTask(int taskId) async {
    await apiClient.delete('tasks/$taskId');
  }

  Future<TaskCategory> createCategory(String name) async => _parse(() async {
    final response = await apiClient.post(
      'tasks/categories',
      body: {'name': name.trim()},
    );
    return TaskCategory.fromJson(_object(response));
  });

  Future<TaskCategory> renameCategory(int id, String name) async =>
      _parse(() async {
        final response = await apiClient.patch(
          'tasks/categories/$id',
          body: {'name': name.trim()},
        );
        return TaskCategory.fromJson(_object(response));
      });

  Future<void> deleteCategory(int id) async {
    await apiClient.delete('tasks/categories/$id');
  }

  Future<List<Map<String, dynamic>>> taskHistory(int taskId) async =>
      _parse(() async {
        final response = await apiClient.get('tasks/$taskId/history');
        if (response is! List) {
          throw const FormatException('Expected a task history list');
        }
        return response.map(_object).toList(growable: false);
      });

  Future<TaskAnalytics> analytics({
    String granularity = 'weekly',
    DateTime? startDate,
    DateTime? endDate,
  }) async => _parse(() async {
    final response = await apiClient.get(
      'tasks/analytics',
      queryParameters: {
        'granularity': granularity,
        if (startDate != null) 'start_date': _dateOnly(startDate),
        if (endDate != null) 'end_date': _dateOnly(endDate),
      },
    );
    return TaskAnalytics.fromJson(_object(response));
  });

  Future<TaskRecord> _taskMutation(Future<Object?> response) async =>
      _parse(() async {
        return TaskRecord.fromJson(_object(await response));
      });

  Future<T> _parse<T>(Future<T> Function() operation) async {
    try {
      return await operation();
    } on ApiException {
      rethrow;
    } on Object {
      throw const ApiException(
        message: 'The server returned an invalid task response.',
      );
    }
  }

  static Map<String, dynamic> _object(Object? value) {
    if (value is Map<String, dynamic>) return value;
    throw const FormatException('Expected an object');
  }

  static String? _trimOrNull(String? value) =>
      value == null || value.trim().isEmpty ? null : value.trim();

  static String _dateOnly(DateTime value) =>
      '${value.year.toString().padLeft(4, '0')}-'
      '${value.month.toString().padLeft(2, '0')}-'
      '${value.day.toString().padLeft(2, '0')}';
}
