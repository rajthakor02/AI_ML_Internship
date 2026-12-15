import 'package:material_ui/material_ui.dart';

class AppTheme {
  static const navy = Color(0xFF15264B);
  static const blue = Color(0xFF2864F0);
  static const purple = Color(0xFF7657E8);
  static const canvas = Color(0xFFF7F8FC);

  static ThemeData light() =>
      _build(Brightness.light, canvas, const Color(0xFFFFFFFF));
  static ThemeData dark() =>
      _build(Brightness.dark, const Color(0xFF101522), const Color(0xFF1A2233));

  static ThemeData _build(
      Brightness brightness, Color background, Color surface) {
    final scheme = ColorScheme.fromSeed(
        seedColor: blue,
        brightness: brightness,
        primary:
            brightness == Brightness.light ? navy : const Color(0xFFADC2FF),
        secondary: blue,
        surface: surface);
    return ThemeData(
      useMaterial3: true,
      colorScheme: scheme,
      scaffoldBackgroundColor: background,
      cardTheme: CardThemeData(
          color: surface,
          elevation: 0,
          margin: EdgeInsets.zero,
          shape:
              RoundedRectangleBorder(borderRadius: BorderRadius.circular(20))),
      appBarTheme: AppBarTheme(
          backgroundColor: background,
          foregroundColor: scheme.primary,
          centerTitle: false,
          elevation: 0),
      inputDecorationTheme: InputDecorationTheme(
          filled: true,
          fillColor: surface,
          border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(16),
              borderSide: BorderSide.none)),
      floatingActionButtonTheme: const FloatingActionButtonThemeData(
          backgroundColor: blue, foregroundColor: Colors.white),
    );
  }
}
