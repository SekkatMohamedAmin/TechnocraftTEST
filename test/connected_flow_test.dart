// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'dart:async';
import 'dart:convert';

import 'package:bea_mobile/core/network/api_client.dart';
import 'package:bea_mobile/core/network/api_exception.dart';
import 'package:bea_mobile/core/storage/token_store.dart';
import 'package:bea_mobile/features/auth/dev_session.dart';
import 'package:bea_mobile/features/kyc/kyc_screen.dart';
import 'package:bea_mobile/features/wallet/wallet_screen.dart';
import 'package:bea_mobile/features/payments/payment_screen.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(() => FlutterSecureStorage.setMockInitialValues({}));
  ApiClient api(MockClientHandler handler) => ApiClient(
    tokenStore: TokenStore(),
    baseUrl: 'https://example.test',
    client: MockClient(handler),
  );

  test('login data is validated before a token is stored', () async {
    final json = {
      'access_token': 'test-token',
      'token_type': 'bearer',
      'user_id': 'user_a',
    };
    final session = DevSession.fromJson(json, 'user_a');
    final store = TokenStore();
    await store.saveSession(token: session.token, userId: session.userId);
    expect(await TokenStore().readSession(), ('test-token', 'user_a'));
    expect(
      () => DevSession.fromJson(json, 'user_b'),
      throwsA(isA<ApiException>()),
    );
    await store.clear();
    expect(await store.readSession(), (null, null));
  });

  testWidgets('wallet shows loading and recovers after an error', (
    tester,
  ) async {
    final first = Completer<http.Response>();
    var count = 0;
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: WalletScreen(
            api: api(
              (_) => count++ == 0
                  ? first.future
                  : Future.value(
                      http.Response(
                        '{"balance":"1234.50","currency":"DZD","status":"ACTIVE"}',
                        200,
                      ),
                    ),
            ),
            userId: 'user_a',
            kycState: null,
            onKyc: () {},
            onPayments: () {},
            onProfile: () {},
          ),
        ),
      ),
    );
    await tester.pump();
    expect(find.byType(CircularProgressIndicator), findsOneWidget);
    first.complete(http.Response('{}', 503));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Réessayer'));
    await tester.pumpAndSettle();
    expect(find.text('1 234,50 DZD', findRichText: true), findsNothing);
    await tester.tap(find.byTooltip('Afficher le solde'));
    await tester.pumpAndSettle();
    expect(find.text('1 234,50 DZD', findRichText: true), findsOneWidget);
  });

  for (final outcome in ['MANUAL_REVIEW', 'INSUFFICIENT_EVIDENCE']) {
    testWidgets('KYC renders $outcome and separate evidence results', (
      tester,
    ) async {
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: KycScreen(
              onSessionChanged: (_, _) {},
              api: api(
                (request) async => http.Response(
                  jsonEncode({
                    'session_id': 'kyc_1',
                    'state': 'MANUAL_REVIEW',
                    'permitted_next_actions': [],
                    'verification_result': {
                      'overall_status': outcome,
                      'identity_similarity': {'status': 'PASS', 'score': 0.99},
                      'passive_anti_spoofing': {'status': 'UNAVAILABLE'},
                      'temporal_liveness': {'status': 'NOT_IMPLEMENTED'},
                    },
                  }),
                  201,
                ),
              ),
            ),
          ),
        ),
      );
      await tester.tap(find.text('Créer une session KYC'));
      await tester.pumpAndSettle();
      await tester.scrollUntilVisible(find.text('Vivacité temporelle'), 300);
      expect(find.text(outcome), findsOneWidget);
      expect(find.text('NOT_IMPLEMENTED'), findsOneWidget);
      expect(find.text('APPROVED'), findsNothing);
    });
  }

  testWidgets('a policy denial displays a blocked payment', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: PaymentScreen(
            verificationSessionId: 'kyc_1',
            api: api((request) async {
              expect(
                jsonDecode(request.body)['verification_session_id'],
                'kyc_1',
              );
              return http.Response(
                '{"error":{"code":"BIOMETRIC_VERIFICATION_INSUFFICIENT"}}',
                409,
              );
            }),
          ),
        ),
      ),
    );
    await tester.enterText(find.byType(TextFormField).at(0), '25.00');
    await tester.enterText(find.byType(TextFormField).at(1), 'merchant-1');
    FocusManager.instance.primaryFocus?.unfocus();
    await tester.pumpAndSettle();
    final button = find.text('Demander l’autorisation');
    await tester.ensureVisible(button);
    await tester.pumpAndSettle();
    await tester.tap(button);
    await tester.pumpAndSettle();
    await tester.drag(find.byType(ListView), const Offset(0, -450));
    await tester.pumpAndSettle();
    expect(find.text('Paiement bloqué'), findsOneWidget);
    expect(find.text('Paiement autorisé'), findsNothing);
  });
  for (final confirmed in [true, false]) {
    testWidgets(
      'a pending payment is sent once and finishes with confirmation=$confirmed',
      (tester) async {
        final pending = Completer<http.Response>();
        var requests = 0;
        var walletRefreshes = 0;
        await tester.pumpWidget(
          MaterialApp(
            home: Scaffold(
              body: PaymentScreen(
                verificationSessionId: 'kyc_1',
                onAuthorized: () => walletRefreshes++,
                api: api((request) {
                  requests++;
                  return pending.future;
                }),
              ),
            ),
          ),
        );
        await tester.enterText(find.byType(TextFormField).at(0), '25');
        await tester.enterText(find.byType(TextFormField).at(1), 'merchant-1');
        final submit = tester
            .widget<ElevatedButton>(find.byType(ElevatedButton))
            .onPressed!;
        submit();
        submit();
        await tester.pump();
        expect(requests, 1);
        expect(walletRefreshes, 0);
        expect(find.text('Paiement autorisé'), findsNothing);
        expect(
          tester.widget<ElevatedButton>(find.byType(ElevatedButton)).onPressed,
          isNull,
        );
        pending.complete(
          confirmed
              ? http.Response(
                  jsonEncode({
                    'status': 'AUTHORIZED',
                    'payment_id': 'pay_1',
                    'amount': '25.00',
                    'currency': 'DZD',
                    'recipient_reference': 'merchant-1',
                  }),
                  200,
                )
              : http.Response('{}', 502),
        );
        await tester.pumpAndSettle();
        await tester.drag(find.byType(ListView), const Offset(0, -600));
        await tester.pumpAndSettle();
        expect(walletRefreshes, confirmed ? 1 : 0);
        expect(
          find.text(
            confirmed ? 'Paiement autorisé' : 'Confirmation en attente',
          ),
          findsOneWidget,
        );
        submit();
        await tester.pump();
        expect(requests, 1);
      },
    );
  }
}
