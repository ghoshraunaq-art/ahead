import 'package:flutter/foundation.dart';

import '../../../core/api/api_exception.dart';
import '../data/planning_repository.dart';

class PlanningController extends ChangeNotifier {
  PlanningController(this.repository);
  final PlanningRepository repository;

  Map<String, dynamic>? weeklyPlan;
  bool loading = false;
  String? errorMessage;
  int _generation = 0;

  Future<void> load() async {
    final generation = ++_generation;
    loading = true;
    errorMessage = null;
    notifyListeners();
    try {
      final result = await repository.weeklyOverview();
      if (generation != _generation) return;
      weeklyPlan = result;
    } on ApiException catch (error) {
      if (generation == _generation) errorMessage = error.message;
    } on FormatException {
      if (generation == _generation) {
        errorMessage = 'The weekly planning response was invalid.';
      }
    } finally {
      if (generation == _generation) {
        loading = false;
        notifyListeners();
      }
    }
  }

  void clearForLogout() {
    _generation++;
    weeklyPlan = null;
    loading = false;
    errorMessage = null;
    notifyListeners();
  }
}
