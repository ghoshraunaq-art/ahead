import 'package:flutter/foundation.dart';

import '../../../core/api/api_exception.dart';
import '../data/routine_repository.dart';
import '../domain/routine.dart';

class RoutineController extends ChangeNotifier {
  RoutineController(this.repository);
  final RoutineRepository repository;
  List<RoutineRecord> routines = [];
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
  }) async {
    try {
      final routine = await repository.create(
        title: title,
        weekdays: weekdays,
        startTime: startTime,
        endTime: endTime,
        timezone: timezone,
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

  void clearForLogout() {
    routines = [];
    errorMessage = null;
    notifyListeners();
  }
}
