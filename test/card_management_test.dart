import 'package:bea_mobile/main.dart';
// Match the Material API used by the app's stable Flutter target.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  setUp(() => FlutterSecureStorage.setMockInitialValues({}));

  Future<void> accounts(WidgetTester tester) async {
    tester.view.physicalSize = const Size(375, 812);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(const BeaApp());
    await tester.tap(find.text('J’ai déjà un compte'));
    await tester.pumpAndSettle();
    for (var i = 0; i < 6; i++) {
      await tester.tap(find.widgetWithText(TextButton, '1'));
      await tester.pump();
    }
    await tester.pumpAndSettle();
    await tester.tap(find.text('Comptes'));
    await tester.pumpAndSettle();
  }

  Future<void> tapText(WidgetTester tester, String title) async {
    final item = find.text(title);
    await tester.ensureVisible(item);
    await tester.pumpAndSettle();
    await tester.tap(item);
    await tester.pumpAndSettle();
  }

  testWidgets(
    'card lock requires confirmation, restores preferences and remasks details',
    (tester) async {
      await accounts(tester);
      await tester.scrollUntilVisible(find.text('Afficher les détails'), 320);
      await tapText(tester, 'Afficher les détails');
      expect(find.textContaining('0000   0000'), findsOneWidget);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await tester.pumpAndSettle();
      expect(find.textContaining('0000   0000'), findsNothing);
      await tapText(tester, 'Blocage temporaire');
      expect(find.text('Bloquer cette carte ?'), findsOneWidget);
      await tapText(tester, 'Annuler');
      expect(find.text('Carte bloquée'), findsNothing);
      await tapText(tester, 'Blocage temporaire');
      await tapText(tester, 'Bloquer la carte');
      expect(find.text('Carte bloquée'), findsOneWidget);
      expect(
        tester
            .widget<SwitchListTile>(
              find.widgetWithText(SwitchListTile, 'Paiements en ligne'),
            )
            .onChanged,
        isNull,
      );
      await tester.pumpWidget(const SizedBox());
      await accounts(tester);
      await tester.scrollUntilVisible(find.text('Carte bloquée'), 320);
      await tapText(tester, 'Blocage temporaire');
      await tapText(tester, 'Débloquer la carte');
      expect(find.text('Carte bloquée'), findsNothing);
      expect(
        tester
            .widget<SwitchListTile>(
              find.widgetWithText(SwitchListTile, 'Paiements en ligne'),
            )
            .value,
        isTrue,
      );
    },
  );

  testWidgets(
    'all six products are available and a confirmed branch draft survives relaunch',
    (tester) async {
      await accounts(tester);
      await tester.scrollUntilVisible(find.text('Demander une carte'), 320);
      await tapText(tester, 'Demander une carte');
      for (final product in [
        'Prépayée',
        'Classique',
        'Platinum',
        'World Elite',
      ]) {
        expect(find.text(product), findsOneWidget);
      }
      await tapText(tester, 'Entreprises');
      expect(find.text('Business'), findsOneWidget);
      await tapText(tester, 'World Business');
      await tapText(tester, 'Préparer la demande');
      await tapText(tester, 'Annuler');
      expect(find.text('Demande de carte'), findsOneWidget);
      await tapText(tester, 'Préparer la demande');
      await tapText(tester, 'Enregistrer ma demande');
      expect(find.text('Demande préparée'), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
      await accounts(tester);
      await tester.scrollUntilVisible(find.text('Consulter ma demande'), 320);
      expect(find.text('Mastercard World Business'), findsOneWidget);
      await tapText(tester, 'Consulter ma demande');
      expect(find.text('Terminer'), findsOneWidget);
    },
  );
}
