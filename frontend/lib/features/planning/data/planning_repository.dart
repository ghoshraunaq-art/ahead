import '../../../core/api/api_client.dart';

class PlanningRepository {
  const PlanningRepository(this.apiClient);
  final ApiClient apiClient;

  Future<Map<String, dynamic>> weeklyOverview() async {
    final response = await apiClient.get('planning/week');
    if (response is! Map<String, dynamic>) {
      throw const FormatException('Expected a weekly planning response');
    }
    return response;
  }
}
