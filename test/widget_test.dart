import 'package:bea_mobile/main.dart';
// Keep compatibility with stable Flutter SDKs.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('demo sign-in opens banking and history filters operations', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(400, 850);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(const BeaApp());
    await tester.tap(find.text('J’ai déjà un compte'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Se connecter avec Face ID'));
    await tester.pump();
    await tester.pump(const Duration(seconds: 1));
    await tester.pumpAndSettle();
    expect(find.text('Bonjour, Ahmed'), findsOneWidget);
    await tester.tap(find.byTooltip('Masquer le solde'));
    await tester.pumpAndSettle();
    expect(find.text('••••••••'), findsOneWidget);

    await tester.tap(find.text('Transactions'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Entrées'));
    await tester.pumpAndSettle();
    expect(find.text('Salaire'), findsOneWidget);
    expect(find.text('Transfert à Amine B.'), findsNothing);
  });

  testWidgets('welcome opens the account-opening flow', (tester) async {
    tester.view.physicalSize = const Size(375, 740);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(const BeaApp());
    await tester.tap(find.textContaining('Commencer'));
    await tester.pumpAndSettle();
    expect(find.text('Une expérience bancaire complète'), findsOneWidget);
    await tester.tap(find.text('Passer'));
    await tester.pumpAndSettle();
    expect(find.text('Faisons connaissance'), findsOneWidget);
    expect(
      tester
          .widget<FilledButton>(
            find.widgetWithText(FilledButton, 'Recevoir le code'),
          )
          .onPressed,
      isNull,
    );
  });
}
