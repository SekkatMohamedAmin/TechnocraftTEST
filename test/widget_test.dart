import 'package:bea_mobile/main.dart';
import 'package:bea_mobile/app/motion.dart';
// Keep compatibility with stable Flutter SDKs.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('reduced motion reveals new content immediately', (tester) async {
    Widget screen(int step) => MediaQuery(
      data: const MediaQueryData(disableAnimations: true),
      child: Directionality(
        textDirection: TextDirection.ltr,
        child: Reveal(change: step, child: Text('Étape $step')),
      ),
    );
    await tester.pumpWidget(screen(1));
    await tester.pumpWidget(screen(2));
    expect(tester.widget<Opacity>(find.byType(Opacity)).opacity, 1);
    expect(find.text('Étape 1'), findsNothing);
    expect(find.text('Étape 2'), findsOneWidget);
    expect(tester.binding.hasScheduledFrame, isFalse);
  });

  testWidgets(
    'Platinum card settles after a drag and lets the account page scroll',
    (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: ListView(
              children: [
                const SizedBox(width: 320, child: PlatinumCard()),
                Container(height: 1000),
              ],
            ),
          ),
        ),
      );
      final card = find.byType(PlatinumCard);
      final transform = find
          .descendant(of: card, matching: find.byType(Transform))
          .first;
      final center = tester.getCenter(card);
      final finger = await tester.startGesture(center);
      await finger.moveBy(const Offset(28, 0));
      await finger.moveBy(const Offset(80, 0));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 100));
      expect(
        tester.widget<Transform>(transform).transform.entry(0, 2).abs(),
        greaterThan(.01),
      );
      await finger.up();
      await tester.pumpAndSettle();
      expect(tester.widget<Transform>(transform).transform.entry(0, 2), 0);
      await tester.drag(card, const Offset(0, -160));
      await tester.pumpAndSettle();
      expect(
        tester.state<ScrollableState>(find.byType(Scrollable)).position.pixels,
        greaterThan(0),
      );
    },
  );

  testWidgets(
    'reduced motion puts the balance and payment seal in their final states',
    (tester) async {
      await tester.pumpWidget(
        const MediaQuery(
          data: MediaQueryData(disableAnimations: true),
          child: Directionality(
            textDirection: TextDirection.ltr,
            child: Column(
              children: [
                BalanceReveal(value: 'a', child: Text('1 250 DZD')),
                FingerprintSweep(
                  active: true,
                  color: Colors.blue,
                  child: Text('Lecture'),
                ),
                ApprovalSeal(size: 32, color: Colors.green),
              ],
            ),
          ),
        ),
      );
      final seal = tester.widget<TweenAnimationBuilder<double>>(
        find.byType(TweenAnimationBuilder<double>),
      );
      expect(seal.tween.begin, 1);
      expect(seal.duration, Duration.zero);
      expect(find.byType(FractionalTranslation), findsNothing);
      expect(find.text('1 250 DZD'), findsOneWidget);
      await tester.pumpAndSettle();
      expect(tester.binding.hasScheduledFrame, isFalse);
    },
  );

  testWidgets(
    'keypad press feedback releases on cancel and a tap enters one digit',
    (tester) async {
      final digits = <String>[];
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: NumberPad(onDigit: digits.add, onDelete: () {}),
          ),
        ),
      );
      final key = find.widgetWithText(TextButton, '1');
      final scale = find.ancestor(
        of: key,
        matching: find.byType(AnimatedScale),
      );
      final gesture = await tester.startGesture(tester.getCenter(key));
      await tester.pump();
      expect(tester.widget<AnimatedScale>(scale).scale, lessThan(1));
      await gesture.cancel();
      await tester.pumpAndSettle();
      expect(digits, isEmpty);
      expect(tester.widget<AnimatedScale>(scale).scale, 1);
      await tester.tap(key);
      await tester.pumpAndSettle();
      expect(digits, ['1']);
    },
  );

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
    final search = find.byType(TextFormField);
    await tester.enterText(search, '5000');
    await tester.pumpAndSettle();
    expect(find.text('Salaire'), findsOneWidget);
    await tester.enterText(search, 'VIR-2511-7730-0412');
    await tester.pumpAndSettle();
    expect(find.text('Aucune opération trouvée'), findsOneWidget);
    await tester.ensureVisible(find.text('Réinitialiser les filtres'));
    await tester.tap(find.text('Réinitialiser les filtres'));
    await tester.pumpAndSettle();
    await tester.enterText(search, 'VIR-2511-7730-0412');
    await tester.pumpAndSettle();
    expect(find.text('Transfert à Amine B.'), findsOneWidget);
    expect(find.text('Salaire'), findsNothing);
  });

  testWidgets(
    'a QR debit has one reusable receipt and updates the demo wallet once',
    (tester) async {
      tester.view.physicalSize = const Size(390, 844);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      await tester.pumpWidget(const BeaApp());
      await tester.tap(find.text('J’ai déjà un compte'));
      await tester.pumpAndSettle();
      for (int i = 0; i < 6; i++) {
        await tester.tap(find.widgetWithText(TextButton, '1'));
        await tester.pump();
      }
      await tester.pumpAndSettle();
      await tester.tap(find.text('Transactions'));
      await tester.pumpAndSettle();
      await tester.tap(find.byTooltip('Payer par QR'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 1200));
      await tester.pump(const Duration(seconds: 3));
      expect(
        find.text('Touchez pour confirmer avec votre empreinte'),
        findsNothing,
      );
      await tester.tap(find.text('Essayer le QR de démo'));
      await tester.pumpAndSettle();
      final confirm = find.text('Touchez pour confirmer avec votre empreinte');
      await tester.tap(confirm);
      await tester.tap(confirm);
      await tester.pump();
      expect(find.text('Lecture de l’empreinte…'), findsOneWidget);
      await tester.pump(const Duration(seconds: 1));
      await tester.pumpAndSettle();
      expect(find.text('Paiement réussi'), findsOneWidget);
      await tester.tap(find.text('Voir le reçu'));
      await tester.pumpAndSettle();
      expect(find.text('Télécharger'), findsOneWidget);
      expect(find.text('Partager'), findsOneWidget);
      await tester.tap(find.byTooltip('Fermer'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Retour à l’accueil'));
      await tester.pumpAndSettle();
      expect(find.text('Bonjour, Ahmed'), findsOneWidget);
      expect(
        find.textContaining('1 246 250', findRichText: true),
        findsOneWidget,
      );
      expect(find.text('Supermarché El Amir'), findsOneWidget);
      await tester.tap(find.text('Transactions'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Supermarché El Amir'));
      await tester.pumpAndSettle();
      expect(find.text('QRP-2511-2700-0001'), findsOneWidget);
    },
  );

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
