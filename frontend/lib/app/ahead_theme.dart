import 'package:material_ui/material_ui.dart';

ThemeData buildAheadTheme() {
  const brandGreen = Color(0xFF28695B);
  final colorScheme = ColorScheme.fromSeed(
    seedColor: brandGreen,
    brightness: Brightness.light,
  );

  return ThemeData(
    useMaterial3: true,
    colorScheme: colorScheme,
    scaffoldBackgroundColor: const Color(0xFFF7F8F6),
    inputDecorationTheme: const InputDecorationTheme(
      border: OutlineInputBorder(),
    ),
  );
}
