import 'package:bea_mobile/core/network/api_client.dart';
import 'package:bea_mobile/core/network/api_exception.dart';
import 'package:bea_mobile/core/storage/token_store.dart';
import 'package:bea_mobile/features/payments/payment_authorize_request.dart';
import 'package:bea_mobile/features/wallet/wallet_model.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

class _MemoryTokenStore extends TokenStore {
  String? token = 'test-token';
  int clearCalls = 0;

  @override
  Future<(String?, String?)> readSession() async => (token, 'user_a');

  @override
  Future<void> clear() async {
    clearCalls++;
    token = null;
  }
}

void main() {
  test('wallet response parses authoritative decimal balance and status', () {
    final wallet = WalletSnapshot.fromJson({
      'currency': 'DZD',
      'balance': '1200.50',
      'status': 'ACTIVE',
    });

    expect(wallet.balance, '1200.50');
    expect(wallet.currency, 'DZD');
    expect(wallet.status, 'ACTIVE');
  });

  test('payment serialization only contains backend-approved fields', () {
    final request = PaymentAuthorizeRequest(
      amount: '25.00',
      currency: 'DZD',
      recipientReference: 'merchant-1',
      verificationSessionId: 'kyc_sess_1',
    ).toJson();

    expect(request, {
      'amount': '25.00',
      'currency': 'DZD',
      'recipient_reference': 'merchant-1',
      'verification_session_id': 'kyc_sess_1',
    });
    expect(request.keys, isNot(contains('biometric_approved')));
    expect(request.keys, isNot(contains('authorized')));
    expect(request.keys, isNot(contains('wallet_owner_id')));
  });

  test('authenticated API requests attach the stored bearer token', () async {
    final store = _MemoryTokenStore();
    final client = ApiClient(
      baseUrl: 'https://example.test',
      tokenStore: store,
      client: MockClient((request) async {
        expect(request.headers['Authorization'], 'Bearer test-token');
        return http.Response(
          '{"currency":"DZD","balance":"10.00","status":"ACTIVE"}',
          200,
        );
      }),
    );

    final result = await client.get('/api/v1/wallet');
    expect(result['balance'], '10.00');
  });

  test('HTTP 401 clears credentials and returns a safe message', () async {
    final store = _MemoryTokenStore();
    var redirected = false;
    final client = ApiClient(
      baseUrl: 'https://example.test',
      tokenStore: store,
      onUnauthorized: () async => redirected = true,
      client: MockClient(
        (_) async => http.Response(
          '{"detail":{"code":"TOKEN_EXPIRED","message":"internal detail"}}',
          401,
        ),
      ),
    );

    await expectLater(
      client.get('/api/v1/wallet'),
      throwsA(
        isA<ApiException>()
            .having((error) => error.statusCode, 'status code', 401)
            .having(
              (error) => error.message,
              'safe message',
              'Session expirée. Veuillez vous reconnecter.',
            )
            .having(
              (error) => error.message,
              'does not expose backend detail',
              isNot(contains('internal')),
            ),
      ),
    );
    expect(store.clearCalls, 1);
    expect(redirected, isTrue);
  });

  test(
    'payment policy rejection is mapped to an explicit blocked-payment state',
    () async {
      final client = ApiClient(
        baseUrl: 'https://example.test',
        tokenStore: _MemoryTokenStore(),
        client: MockClient(
          (_) async => http.Response(
            '{"error":{"code":"BIOMETRIC_VERIFICATION_INSUFFICIENT","message":"Payment authorization rejected"}}',
            409,
          ),
        ),
      );

      await expectLater(
        client.post('/api/v1/payments/authorize', body: const {}),
        throwsA(
          isA<ApiException>()
              .having((error) => error.statusCode, 'status code', 409)
              .having(
                (error) => error.message,
                'blocked payment explanation',
                'Paiement bloqué : les preuves biométriques disponibles ne suffisent pas à autoriser ce paiement.',
              ),
        ),
      );
    },
  );

  test('ApiClient allows remote HTTP URLs when requireHttps is false and resolves WS URIs', () async {
    final client = ApiClient(
      baseUrl: 'http://10.80.32.133:8000',
      requireHttps: false,
      tokenStore: _MemoryTokenStore(),
      client: MockClient((request) async {
        expect(request.url.scheme, 'http');
        expect(request.url.host, '10.80.32.133');
        return http.Response(
          '{"currency":"DZD","balance":"10.00","status":"ACTIVE"}',
          200,
        );
      }),
    );

    final result = await client.get('/api/v1/wallet');
    expect(result['balance'], '10.00');
    expect(
      client
          .webSocketUri(
            '/api/v1/kyc/sessions/kyc_1/liveness/guide',
            query: {'token': 'abc'},
          )
          .toString(),
      'ws://10.80.32.133:8000/api/v1/kyc/sessions/kyc_1/liveness/guide?token=abc',
    );
    final tlsClient = ApiClient(
      baseUrl: 'https://bea.example.test',
      requireHttps: true,
      tokenStore: _MemoryTokenStore(),
    );
    expect(
      tlsClient.webSocketUri('/api/v1/auth/login/lver_1/guide').toString(),
      'wss://bea.example.test/api/v1/auth/login/lver_1/guide',
    );
  });
}
