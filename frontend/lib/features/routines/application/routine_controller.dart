import 'package:flutter/foundation.dart';

import '../../../core/api/api_exception.dart';
import '../data/routine_repository.dart';
import '../domain/routine.dart';
import '../domain/routine_occurrence.dart';

class RoutineController extends ChangeNotifier {
  RoutineController(this.repository);
  final RoutineRepository repository;
  List<RoutineRecord> routines = [];
  List<RoutineOccurrenceRecord> occurrences = [];
  bool loading = false;
  String? errorMessage;

  Future<void> load() async {
    loading = true;
    errorMessage = null;
    notifyListeners();
    try {
      routines = await repository.list();
    } on ApiException catch (e) {
      errorMessage = e.message;
    } on FormatException {
      errorMessage = 'The routines response was invalid.';
    }
    loading = false;
    notifyListeners();
  }

  Future<bool> create({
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
    try {
      final routine = await repository.create(
        title: title,
        weekdays: weekdays,
        startTime: startTime,
        endTime: endTime,
        timezone: timezone,
        description: description,
        recurrenceRule: recurrenceRule,
        startDate: startDate,
        endDate: endDate,
      );
      routines = [...routines, routine];
      notifyListeners();
      return true;
    } on ApiException catch (e) {
      errorMessage = e.message;
      notifyListeners();
      return false;
    }
  }

  Future<void> toggle(RoutineRecord routine) async {
    try {
      final updated = await repository.update(routine.id, {
        'is_active': !routine.isActive,
      });
      routines = routines
          .map((item) => item.id == routine.id ? updated : item)
          .toList();
      notifyListeners();
    } on ApiException catch (e) {
      errorMessage = e.message;
      notifyListeners();
    }
  }

  Future<void> update(
    RoutineRecord routine,
    Map<String, Object?> values,
  ) async {
    try {
      final updated = await repository.update(routine.id, values);
      routines = routines
          .map((item) => item.id == routine.id ? updated : item)
          .toList();
      notifyListeners();
    } on ApiException catch (e) {
      errorMessage = e.message;
      notifyListeners();
    }
  }

  Future<void> remove(RoutineRecord routine) async {
    try {
      await repository.delete(routine.id);
      routines = routines.where((item) => item.id != routine.id).toList();
      notifyListeners();
    } on ApiException catch (e) {
      errorMessage = e.message;
      notifyListeners();
    }
  }

  Future<void> loadOccurrences({
    required String startDate,
    required String endDate,
  }) async {
    try {
      occurrences = await repository.listOccurrences(
        startDate: startDate,
        endDate: endDate,
      );
      errorMessage = null;
    } on ApiException catch (e) {
      errorMessage = e.message;
    } on FormatException {
      errorMessage = 'The routine occurrences response was invalid.';
    }
    notifyListeners();
  }

  Future<void> generateOccurrences({
    required String startDate,
    required String endDate,
  }) async {
    try {
      await repository.generateOccurrences(
        startDate: startDate,
        endDate: endDate,
      );
      await loadOccurrences(startDate: startDate, endDate: endDate);
    } on ApiException catch (e) {
      errorMessage = e.message;
      notifyListeners();
    } on FormatException {
      errorMessage = 'The generated occurrences response was invalid.';
      notifyListeners();
    }
  }

  Future<void> updateOccurrence(
    RoutineOccurrenceRecord occurrence,
    String status,
  ) async {
    try {
      final updated = await repository.updateOccurrence(occurrence.id, {
        'status': status,
      });
      occurrences = occurrences
          .map((item) => item.id == occurrence.id ? updated : item)
          .toList();
      errorMessage = null;
      notifyListeners();
    } on ApiException catch (e) {
      errorMessage = e.message;
      notifyListeners();
    } on FormatException {
      errorMessage = 'The updated routine occurrence was invalid.';
      notifyListeners();
    }
  }

  Future<bool> rescheduleOccurrence(
    RoutineOccurrenceRecord occurrence, {
    required DateTime startsAt,
    required DateTime? endsAt,
  }) async {
    try {
      final updated = await repository.updateOccurrence(occurrence.id, {
        'starts_at': startsAt.toUtc().toIso8601String(),
        'ends_at': endsAt?.toUtc().toIso8601String(),
      });
      occurrences = occurrences
          .map((item) => item.id == occurrence.id ? updated : item)
          .toList();
      errorMessage = null;
      notifyListeners();
      return true;
    } on ApiException catch (e) {
      errorMessage = e.message;
      notifyListeners();
      return false;
    } on FormatException {
      errorMessage = 'The updated routine occurrence was invalid.';
      notifyListeners();
      return false;
    }
  }

  void clearForLogout() {
    loading = false;
    routines = [];
    occurrences = [];
    errorMessage = null;
    notifyListeners();
  }
}
