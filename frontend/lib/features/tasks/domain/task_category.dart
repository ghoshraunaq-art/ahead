class TaskCategory {
  const TaskCategory({required this.id, required this.name});

  final int id;
  final String name;

  factory TaskCategory.fromJson(Map<String, dynamic> json) =>
      TaskCategory(id: json['id'] as int, name: json['name'] as String);
}
