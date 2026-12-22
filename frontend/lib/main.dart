import 'package:ahead/app/app_config.dart';
import 'package:ahead/app/ahead_app.dart';
import 'package:ahead/core/api/api_client.dart';
import 'package:ahead/features/tasks/application/task_controller.dart';
import 'package:ahead/features/tasks/data/task_repository.dart';
import 'package:ahead/features/assistant/application/assistant_controller.dart';
import 'package:ahead/features/assistant/data/assistant_repository.dart';
import 'package:ahead/features/routines/application/routine_controller.dart';
import 'package:ahead/features/routines/data/routine_repository.dart';
import 'package:ahead/features/planning/application/planning_controller.dart';
import 'package:ahead/features/planning/data/planning_repository.dart';
import 'package:ahead/core/time/user_timezone.dart';
import 'package:ahead/features/auth/application/auth_controller.dart';
import 'package:ahead/features/auth/data/auth_repository.dart';
import 'package:ahead/features/auth/domain/memory_session_store.dart';
import 'package:flutter/widgets.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  initializeUserTimezoneDatabase();

  final config = AppConfig.fromEnvironment();
  final sessionStore = MemorySessionStore();
  final apiClient = ApiClient(
    baseUri: config.apiBaseUri,
    tokenProvider: () => sessionStore.accessToken,
    onUnauthorized: sessionStore.clear,
  );
  final authController = AuthController(
    repository: AuthRepository(
      apiClient: apiClient,
      sessionStore: sessionStore,
    ),
    sessionStore: sessionStore,
  );
  final assistantController = AssistantController(
    AssistantRepository(apiClient),
  );

  runApp(
    AheadApp(
      authController: authController,
      taskController: TaskController(TaskRepository(apiClient)),
      assistantController: assistantController,
      routineController: RoutineController(RoutineRepository(apiClient)),
      planningController: PlanningController(PlanningRepository(apiClient)),
    ),
  );
}
