import 'package:flutter/foundation.dart';

import '../../../core/api/api_exception.dart';
import '../data/task_repository.dart';
import '../domain/task.dart';
import '../domain/task_analytics.dart';
import '../domain/task_category.dart';

enum TaskFilter {
  allActive,
  pending,
  inProgress,
  overdue,
  completed,
  cancelled,
}

class TaskController extends ChangeNotifier {
  TaskController(this.repository);

  final TaskRepository repository;
  List<TaskRecord> tasks = const [];
  List<TaskCategory> categories = const [];
  TaskAnalytics? analytics;
  TaskFilter filter = TaskFilter.allActive;
  bool loading = false;
  bool saving = false;
  String? errorMessage;
  int _generation = 0;
  int _loadGeneration = 0;

  void clearForLogout() {
    _generation += 1;
    _loadGeneration += 1;
    tasks = const [];
    categories = const [];
    analytics = null;
    filter = TaskFilter.allActive;
    loading = false;
    saving = false;
    errorMessage = null;
  }

  List<TaskRecord> get visibleTasks {
    final now = DateTime.now().toUtc();
    return tasks
        .where((task) {
          if (task.deletedAt != null) return false;
          switch (filter) {
            case TaskFilter.allActive:
              return task.status == TaskStatus.pending ||
                  task.status == TaskStatus.inProgress;
            case TaskFilter.pending:
              return task.status == TaskStatus.pending;
            case TaskFilter.inProgress:
              return task.status == TaskStatus.inProgress;
            case TaskFilter.overdue:
              return (task.status == TaskStatus.pending ||
                      task.status == TaskStatus.inProgress) &&
                  task.dueAt != null &&
                  task.dueAt!.toUtc().isBefore(now);
            case TaskFilter.completed:
              return task.status == TaskStatus.completed;
            case TaskFilter.cancelled:
              return task.status == TaskStatus.cancelled;
          }
        })
        .toList(growable: false);
  }

  void setFilter(TaskFilter value) {
    filter = value;
    notifyListeners();
  }

  void clearError() {
    errorMessage = null;
    notifyListeners();
  }

  Future<void> load() async {
    final generation = _generation;
    final loadGeneration = ++_loadGeneration;
    loading = true;
    errorMessage = null;
    notifyListeners();
    try {
      final result = await Future.wait<Object>([
        repository.listTasks(),
        repository.listCategories(),
        repository.analytics(),
      ]);
      if (generation != _generation || loadGeneration != _loadGeneration) {
        return;
      }
      tasks = result[0] as List<TaskRecord>;
      categories = result[1] as List<TaskCategory>;
      analytics = result[2] as TaskAnalytics;
    } on ApiException catch (error) {
      if (generation == _generation && loadGeneration == _loadGeneration) {
        errorMessage = error.message;
      }
    } finally {
      if (generation == _generation && loadGeneration == _loadGeneration) {
        loading = false;
        notifyListeners();
      }
    }
  }

  Future<bool> createTask({
    required String title,
    String? description,
    int? categoryId,
    required String priority,
    DateTime? dueAt,
    int? estimatedDurationMinutes,
  }) => _save(() async {
    await repository.createTask(
      title: title,
      description: description,
      categoryId: categoryId,
      priority: priority,
      dueAt: dueAt,
      estimatedDurationMinutes: estimatedDurationMinutes,
    );
  });

  Future<bool> updateTask(
    TaskRecord task, {
    required String title,
    String? description,
    int? categoryId,
    required String priority,
    DateTime? dueAt,
  }) async {
    return _save(() async {
      await repository.updateTask(
        task.id,
        title: title,
        description: description,
        categoryId: categoryId,
        priority: priority,
        dueAt: dueAt,
        rescheduleReason: task.dueAt == dueAt ? null : 'Updated by user',
      );
    });
  }

  Future<bool> complete(TaskRecord task) => _save(() async {
    await repository.setStatus(task.id, 'completed');
  });

  Future<bool> cancel(TaskRecord task, {String? reason}) => _save(() async {
    await repository.setStatus(
      task.id,
      'cancelled',
      cancellationReason: reason,
    );
  });

  Future<bool> reschedule(TaskRecord task, DateTime? dueAt, String? reason) =>
      _save(() async {
        await repository.rescheduleTask(task.id, dueAt: dueAt, reason: reason);
      });

  Future<bool> delete(TaskRecord task) async {
    final generation = _generation;
    saving = true;
    errorMessage = null;
    notifyListeners();
    try {
      await repository.deleteTask(task.id);
      if (generation != _generation) return false;
      await load();
      return true;
    } on ApiException catch (error) {
      if (generation == _generation) errorMessage = error.message;
      return false;
    } finally {
      if (generation == _generation) {
        saving = false;
        notifyListeners();
      }
    }
  }

  Future<List<Map<String, dynamic>>> loadHistory(int taskId) async {
    try {
      return await repository.taskHistory(taskId);
    } on ApiException catch (error) {
      errorMessage = error.message;
      notifyListeners();
      return const [];
    }
  }

  Future<bool> createCategory(String name) => _save(() async {
    await repository.createCategory(name);
  });

  Future<bool> renameCategory(TaskCategory category, String name) =>
      _save(() async {
        await repository.renameCategory(category.id, name);
      });

  Future<bool> deleteCategory(TaskCategory category) => _save(() async {
    await repository.deleteCategory(category.id);
  });

  Future<bool> _save(Future<void> Function() action) async {
    final generation = _generation;
    saving = true;
    errorMessage = null;
    notifyListeners();
    try {
      await action();
      if (generation != _generation) return false;
      await load();
      return true;
    } on ApiException catch (error) {
      if (generation == _generation) errorMessage = error.message;
      return false;
    } finally {
      if (generation == _generation) {
        saving = false;
        notifyListeners();
      }
    }
  }
}
