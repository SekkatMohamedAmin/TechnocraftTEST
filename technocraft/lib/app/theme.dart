// Match the Material API used by the stable Flutter target.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';

abstract final class BeaColors {
  static const navy = Color(0xFF063B70);
  static const deepNavy = Color(0xFF04294F);
  static const sea = Color(0xFF066FAE);
  static const aqua = Color(0xFF00A9CE);
  static const canvas = Color(0xFFF7F9FC);
  static const ink = Color(0xFF122B3F);
  static const muted = Color(0xFF6B7C8E);
  static const faint = Color(0xFF9AA8B6);
  static const line = Color(0xFFE6ECF3);
  static const mist = Color(0xFFEEF4FA);
  static const ok = Color(0xFF12936B);
  static const alert = Color(0xFFD64545);
}

ThemeData buildBeaTheme() {
  final scheme = ColorScheme.fromSeed(
    seedColor: BeaColors.navy,
    primary: BeaColors.navy,
    secondary: BeaColors.aqua,
    surface: Colors.white,
    error: BeaColors.alert,
  );
  return ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    scaffoldBackgroundColor: BeaColors.canvas,
    fontFamily: 'Plus Jakarta Sans',
    appBarTheme: const AppBarTheme(
      backgroundColor: BeaColors.canvas,
      foregroundColor: BeaColors.navy,
      elevation: 0,
      centerTitle: false,
      titleTextStyle: TextStyle(
        color: BeaColors.navy,
        fontSize: 21,
        fontWeight: FontWeight.w800,
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: Colors.white,
      labelStyle: const TextStyle(color: BeaColors.muted),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(16),
        borderSide: const BorderSide(color: BeaColors.line),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(16),
        borderSide: const BorderSide(color: BeaColors.line),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(16),
        borderSide: const BorderSide(color: BeaColors.sea, width: 1.5),
      ),
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 15),
    ),
    elevatedButtonTheme: ElevatedButtonThemeData(
      style: ElevatedButton.styleFrom(
        backgroundColor: BeaColors.navy,
        foregroundColor: Colors.white,
        disabledBackgroundColor: BeaColors.navy.withValues(alpha: .35),
        minimumSize: const Size.fromHeight(54),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18)),
        textStyle: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700),
      ),
    ),
    cardTheme: CardThemeData(
      color: Colors.white,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(22),
        side: const BorderSide(color: BeaColors.line),
      ),
    ),
  );
}
