import 'dart:convert';
import 'dart:typed_data';

import 'package:bea_mobile/core/bank/api_bank_backend.dart';
import 'package:bea_mobile/core/bank/bank_backend.dart';
import 'package:bea_mobile/core/bank/bank_qr.dart';
import 'package:bea_mobile/core/bank/demo_bank_backend.dart';
import 'package:bea_mobile/core/bank/challenge_directions.dart';
import 'package:bea_mobile/core/network/api_client.dart';
import 'package:bea_mobile/core/network/api_exception.dart';
import 'package:bea_mobile/core/storage/token_store.dart';
import 'package:bea_mobile/main.dart'
    show formatDecimalAmount, formatWholeAmount;
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

class _MemoryTokenStore extends TokenStore {
  String? token = 'test-token';
  @override
  Future<(String?, String?)> readSession() async => (token, 'user_a');
  @override
  Future<void> saveSession({
    required String token,
    required String userId,
  }) async => this.token = token;
  @override
  Future<void> clear() async => token = null;
}

void main() {
  group('challenge direction mapping', () {
    test(
      'non-mirrored file: LEFT in the image = the user turns to their own right',
      () {
        expect(
          userTurnFor(ChallengeStep.left, fileIsMirrored: false),
          UserTurn.ownRight,
        );
        expect(
          userTurnFor(ChallengeStep.right, fileIsMirrored: false),
          UserTurn.ownLeft,
        );
        expect(
          userTurnFor(ChallengeStep.center, fileIsMirrored: false),
          UserTurn.faceCamera,
        );
      },
    );

    test('mirrored file flips left and right only', () {
      expect(
        userTurnFor(ChallengeStep.left, fileIsMirrored: true),
        UserTurn.ownLeft,
      );
      expect(
        userTurnFor(ChallengeStep.right, fileIsMirrored: true),
        UserTurn.ownRight,
      );
      expect(
        userTurnFor(ChallengeStep.center, fileIsMirrored: true),
        UserTurn.faceCamera,
      );
    });

    test('default follows the single constant', () {
      expect(kFrontCameraFileIsMirrored, isFalse);
      expect(userTurnFor(ChallengeStep.left), UserTurn.ownRight);
      expect(
        instructionFor(userTurnFor(ChallengeStep.left)),
        contains('votre droite'),
      );
    });

    test('unknown server steps are rejected', () {
      expect(() => ChallengeStep.parse('UP'), throwsA(isA<ApiException>()));
    });
  });

  test('media types come from the extension, then the signature', () {
    final mp4 = Uint8List.fromList([
      0,
      0,
      0,
      24,
      0x66,
      0x74,
      0x79,
      0x70,
      0x69,
      0x73,
      0x6f,
      0x6d,
    ]);
    final mov = Uint8List.fromList([
      0,
      0,
      0,
      20,
      0x66,
      0x74,
      0x79,
      0x70,
      0x71,
      0x74,
      0x20,
      0x20,
    ]);
    expect(videoContentType('/tmp/a.mp4', Uint8List(0)), 'video/mp4');
    expect(videoContentType('/tmp/a.MOV', Uint8List(0)), 'video/quicktime');
    expect(videoContentType('blob:xyz', mp4), 'video/mp4');
    expect(videoContentType('blob:xyz', mov), 'video/quicktime');
    expect(videoContentType('blob:xyz', Uint8List(4)), isNull);
    expect(
      imageContentType(Uint8List.fromList([0xff, 0xd8, 0xff, 0xe0])),
      'image/jpeg',
    );
    expect(
      imageContentType(
        Uint8List.fromList([0x89, 0x50, 0x4e, 0x47, 0, 0, 0, 0]),
      ),
      'image/png',
    );
    expect(imageContentType(Uint8List.fromList([1, 2, 3])), isNull);
  });

  test('server decimals are shown with French grouping', () {
    expect(formatDecimalAmount('10000.00'), '${formatWholeAmount('10000')},00');
    expect(formatDecimalAmount('1234.5'), '${formatWholeAmount('1234')},50');
  });

  group('ApiClient.putBytes', () {
    test(
      'sends raw bytes with the given Content-Type, query and bearer token',
      () async {
        late http.Request seen;
        final client = ApiClient(
          baseUrl: 'https://example.test',
          tokenStore: _MemoryTokenStore(),
          client: MockClient((request) async {
            seen = request;
            return http.Response(
              '{"session_id":"s","state":"BIOMETRIC_PENDING"}',
              200,
            );
          }),
        );
        final bytes = Uint8List.fromList([1, 2, 3, 4]);
        final result = await client.putBytes(
          '/api/v1/kyc/sessions/s/liveness/video',
          bytes: bytes,
          contentType: 'video/mp4',
          query: {'challenge_id': 'lch_1'},
        );
        expect(result['state'], 'BIOMETRIC_PENDING');
        expect(seen.method, 'PUT');
        expect(seen.url.path, '/api/v1/kyc/sessions/s/liveness/video');
        expect(seen.url.queryParameters, {'challenge_id': 'lch_1'});
        expect(seen.headers['Content-Type'], 'video/mp4');
        expect(seen.headers['Authorization'], 'Bearer test-token');
        expect(seen.bodyBytes, bytes);
      },
    );

    test('maps upload errors to safe messages and keeps the code', () async {
      final client = ApiClient(
        baseUrl: 'https://example.test',
        tokenStore: _MemoryTokenStore(),
        client: MockClient(
          (_) async => http.Response(
            '{"error":{"code":"MEDIA_TOO_LARGE","message":"x"}}',
            413,
          ),
        ),
      );
      await expectLater(
        client.putBytes('/x', bytes: Uint8List(1), contentType: 'image/jpeg'),
        throwsA(
          isA<ApiException>()
              .having((e) => e.code, 'code', 'MEDIA_TOO_LARGE')
              .having((e) => e.message, 'message', contains('trop volumineux')),
        ),
      );
    });

    test('401 on an upload clears the session', () async {
      final store = _MemoryTokenStore();
      var expired = false;
      final client = ApiClient(
        baseUrl: 'https://example.test',
        tokenStore: store,
        onUnauthorized: () async => expired = true,
        client: MockClient((_) async => http.Response('{"detail":"no"}', 401)),
      );
      await expectLater(
        client.putBytes('/x', bytes: Uint8List(1), contentType: 'video/mp4'),
        throwsA(isA<ApiException>().having((e) => e.statusCode, 'status', 401)),
      );
      expect(store.token, isNull);
      expect(expired, isTrue);
    });
  });

  group('ApiBankBackend', () {
    ApiBankBackend backend(MockClientHandler handler) {
      final store = _MemoryTokenStore();
      return ApiBankBackend(
        tokenStore: store,
        client: ApiClient(
          baseUrl: 'https://example.test',
          tokenStore: store,
          client: MockClient(handler),
        ),
      );
    }

    test(
      'authorize sends exactly the verified payment and the pver id',
      () async {
        late Map<String, dynamic> body;
        final bank = backend((request) async {
          body = jsonDecode(request.body) as Map<String, dynamic>;
          return http.Response(
            jsonEncode({
              'payment_id': 'pay_1',
              'status': 'AUTHORIZED',
              'reason': 'APPROVED',
              'amount': '250.00',
              'currency': 'DZD',
              'recipient_reference': 'QR:Shop',
              'authorized_at': '2026-11-27T10:00:00Z',
            }),
            200,
          );
        });
        final auth = await bank.authorizePayment(
          PaymentRequest.whole(250, 'QR:Shop'),
          verificationId: 'pver_abc',
        );
        expect(body, {
          'amount': '250.00',
          'currency': 'DZD',
          'recipient_reference': 'QR:Shop',
          'verification_session_id': 'pver_abc',
        });
        expect(auth.authorized, isTrue);
      },
    );

    test('document upload uses the side path and document_type query', () async {
      late http.Request seen;
      final bank = backend((request) async {
        seen = request;
        return http.Response(
          '{"session_id":"kyc_1","state":"CREATED","permitted_next_actions":["upload_document_image"]}',
          200,
        );
      });
      final session = await bank.uploadDocumentImage(
        'kyc_1',
        side: DocumentSide.front,
        type: DocumentType.passport,
        bytes: Uint8List.fromList([0xff, 0xd8, 0xff]),
        contentType: 'image/jpeg',
      );
      expect(seen.method, 'PUT');
      expect(seen.url.path, '/api/v1/kyc/sessions/kyc_1/documents/front');
      expect(seen.url.queryParameters, {'document_type': 'passport'});
      expect(seen.headers['Content-Type'], 'image/jpeg');
      expect(session.allows('upload_document_image'), isTrue);
    });

    test('step-up result and challenge are parsed strictly', () async {
      final bank = backend((request) async {
        if (request.method == 'POST') {
          return http.Response(
            jsonEncode({
              'verification_id': 'pver_1',
              'steps': ['LEFT', 'RIGHT', 'CENTER'],
              'expires_at': '2026-11-27T10:02:00Z',
              'max_video_bytes': 15728640,
            }),
            201,
          );
        }
        return http.Response(
          '{"verification_id":"pver_1","status":"RETRY","reason":"VIDEO_TOO_SHORT"}',
          200,
        );
      });
      final challenge = await bank.createPaymentVerification(
        PaymentRequest.whole(10, 'QR:Shop'),
      );
      expect(challenge.id, 'pver_1');
      expect(challenge.steps, [
        ChallengeStep.left,
        ChallengeStep.right,
        ChallengeStep.center,
      ]);
      expect(challenge.maxVideoBytes, 15728640);
      final result = await bank.uploadPaymentVideo(
        'pver_1',
        RecordedVideo(bytes: Uint8List(1), contentType: 'video/mp4'),
      );
      expect(result.status, StepUpStatus.retry);
    });

    group('transaction pipeline (API §12)', () {
      // FastAPI sends `application/json` (UTF-8): masked phones use '•'.
      http.Response reply(String body, int status) => http.Response.bytes(
        utf8.encode(body),
        status,
        headers: const {'content-type': 'application/json'},
      );

      Map<String, dynamic> intentJson({
        List<String> factors = const ['FACE_VERIFICATION', 'OTP'],
      }) => {
        'intent_id': 'txi_1',
        'type': 'TRANSFER',
        'status': 'PENDING',
        'amount': '60000.00',
        'currency': 'DZD',
        'counterparty': {
          'kind': 'USER',
          'display_name': 'Bob K.',
          'reference': '+213 7•• •• 22 33',
          'verified_by_bank': true,
        },
        'note': 'Loyer',
        'required_factors': factors,
        'completed_factors': <String>[],
        'risk_flags': ['HIGH_VALUE', 'NEW_RECIPIENT'],
        'expires_at': '2026-11-28T10:05:00Z',
        'failure_reason': null,
        'transaction_id': null,
      };

      Map<String, dynamic> receiptJson({bool payer = true}) => {
        'transaction_id': 'txn_1',
        'reference': 'BEA-7K2M9QXA',
        'type': 'TRANSFER',
        'status': 'COMPLETED',
        'direction': payer ? 'DEBIT' : 'CREDIT',
        'amount': '60000.00',
        'currency': 'DZD',
        'payer_display': 'Alice B.',
        'payee_display': 'Bob K.',
        'note': 'Loyer',
        'created_at': '2026-11-28T10:01:00Z',
        'balance_after': '40000.00',
        'security': payer
            ? {
                'factors': ['SESSION', 'FACE_VERIFICATION', 'OTP'],
                'verification_id': 'pver_1',
                'verified_at': '2026-11-28T10:00:30Z',
                'liveness': {'status': 'PASS', 'method': 'ACTIVE_CHALLENGE'},
                'face_match': {'status': 'PASS', 'method': null},
                'anti_spoofing': {'status': 'UNAVAILABLE', 'method': null},
                'otp_verified': true,
              }
            : null,
      };

      test('a phone transfer intent sends only the given fields and parses '
          'the server counterparty', () async {
        late http.Request seen;
        final bank = backend((request) async {
          seen = request;
          return reply(jsonEncode(intentJson()), 201);
        });
        final intent = await bank.createTransactionIntent(
          type: TransactionTypes.transfer,
          recipientPhone: '+213770112233',
          amount: '60000.00',
          note: '  Loyer ',
        );
        expect(seen.method, 'POST');
        expect(seen.url.path, '/api/v1/transactions/intents');
        expect(jsonDecode(seen.body), {
          'type': 'TRANSFER',
          'recipient_phone': '+213770112233',
          'amount': '60000.00',
          'note': 'Loyer',
        });
        expect(intent.id, 'txi_1');
        expect(intent.counterparty.displayName, 'Bob K.');
        expect(intent.counterparty.reference, '+213 7•• •• 22 33');
        expect(intent.counterparty.verifiedByBank, isTrue);
        expect(intent.counterparty.merchant, isFalse);
        expect(intent.needsOtp, isTrue);
        expect(intent.riskFlags, ['HIGH_VALUE', 'NEW_RECIPIENT']);
        expect(intent.expiresAt, DateTime.utc(2026, 11, 28, 10, 5));
      });

      test('a QR intent omits the amount when the code fixes it', () async {
        late Map<String, dynamic> body;
        final bank = backend((request) async {
          body = jsonDecode(request.body) as Map<String, dynamic>;
          return reply(
            jsonEncode(intentJson(factors: ['FACE_VERIFICATION'])),
            201,
          );
        });
        final intent = await bank.createTransactionIntent(
          type: TransactionTypes.qrPayment,
          qrPayload: 'BEAQR1.abc.def',
        );
        expect(body, {'type': 'QR_PAYMENT', 'qr_payload': 'BEAQR1.abc.def'});
        expect(intent.needsOtp, isFalse);
      });

      test('an intent without factors is rejected as incomplete', () async {
        final bank = backend(
          (_) async => reply(jsonEncode(intentJson(factors: const [])), 201),
        );
        await expectLater(
          bank.createTransactionIntent(
            type: TransactionTypes.transfer,
            recipientPhone: '+213770112233',
            amount: '10.00',
          ),
          throwsA(
            isA<ApiException>().having(
              (e) => e.code,
              'code',
              'INVALID_RESPONSE',
            ),
          ),
        );
      });

      test('server error codes reach the UI unchanged', () async {
        final bank = backend(
          (_) async => reply(
            '{"error":{"code":"RECIPIENT_NOT_FOUND","message":"No BEA customer uses this number."}}',
            404,
          ),
        );
        await expectLater(
          bank.createTransactionIntent(
            type: TransactionTypes.transfer,
            recipientPhone: '+213770000000',
            amount: '10.00',
          ),
          throwsA(
            isA<ApiException>()
                .having((e) => e.code, 'code', 'RECIPIENT_NOT_FOUND')
                .having((e) => e.statusCode, 'status', 404),
          ),
        );
      });

      test('face verification is bound to the intent and its result keeps '
          'statuses only', () async {
        final seen = <http.Request>[];
        final bank = backend((request) async {
          seen.add(request);
          if (request.method == 'POST') {
            return reply(
              jsonEncode({
                'verification_id': 'pver_1',
                'steps': ['LEFT', 'CENTER'],
                'expires_at': '2026-11-28T10:02:00Z',
                'recipient_reference': 'txi_1',
                'max_video_bytes': 15728640,
              }),
              201,
            );
          }
          return reply(
            jsonEncode({
              'verification_id': 'pver_1',
              'status': 'APPROVED',
              'reason': 'APPROVED',
              'temporal_liveness': {
                'status': 'PASS',
                'measurable': true,
                'score': 0.91,
                'detail': 'ok',
                'method': 'ACTIVE_CHALLENGE',
              },
              'identity_match': {
                'status': 'PASS',
                'measurable': true,
                'score': 0.73,
                'detail': 'ok',
              },
              'passive_anti_spoofing': {
                'status': 'UNAVAILABLE',
                'measurable': false,
                'detail': 'disabled',
              },
            }),
            200,
          );
        });
        final challenge = await bank.startIntentFaceVerification('txi_1');
        expect(
          seen.first.url.path,
          '/api/v1/transactions/intents/txi_1/face-verification',
        );
        expect(challenge.id, 'pver_1');
        expect(challenge.steps, [ChallengeStep.left, ChallengeStep.center]);
        final result = await bank.uploadPaymentVideo(
          challenge.id,
          RecordedVideo(bytes: Uint8List(1), contentType: 'video/mp4'),
        );
        expect(seen.last.method, 'PUT');
        expect(
          seen.last.url.path,
          '/api/v1/payments/verifications/pver_1/video',
        );
        expect(result.status, StepUpStatus.approved);
        expect(result.liveness?.status, 'PASS');
        expect(result.liveness?.method, 'ACTIVE_CHALLENGE');
        expect(result.identityMatch?.passed, isTrue);
        expect(result.antiSpoofing?.status, 'UNAVAILABLE');
      });

      test('OTP issue parses the simulated channel and its dev code', () async {
        late http.Request seen;
        final bank = backend((request) async {
          seen = request;
          return reply(
            jsonEncode({
              'intent_id': 'txi_1',
              'expires_at': '2026-11-28T10:06:00Z',
              'attempts_remaining': 3,
              'delivery': 'SIMULATED_DEV_CHANNEL',
              'dev_code': '123456',
            }),
            200,
          );
        });
        final otp = await bank.requestIntentOtp('txi_1');
        expect(seen.method, 'POST');
        expect(seen.url.path, '/api/v1/transactions/intents/txi_1/otp');
        expect(otp.simulated, isTrue);
        expect(otp.devCode, '123456');
        expect(otp.attemptsRemaining, 3);
      });

      test('confirm sends the verification id and the OTP only when given, '
          'and parses the payer security summary', () async {
        final bodies = <Object?>[];
        final bank = backend((request) async {
          expect(
            request.url.path,
            '/api/v1/transactions/intents/txi_1/confirm',
          );
          bodies.add(jsonDecode(request.body));
          return reply(jsonEncode(receiptJson()), 200);
        });
        await bank.confirmIntent('txi_1', verificationId: 'pver_1');
        final receipt = await bank.confirmIntent(
          'txi_1',
          verificationId: 'pver_1',
          otp: '123456',
        );
        expect(bodies, [
          {'verification_id': 'pver_1'},
          {'verification_id': 'pver_1', 'otp': '123456'},
        ]);
        expect(receipt.reference, 'BEA-7K2M9QXA');
        expect(receipt.completed, isTrue);
        expect(receipt.incoming, isFalse);
        expect(receipt.counterpartyDisplay, 'Bob K.');
        expect(receipt.balanceAfter, '40000.00');
        final security = receipt.security!;
        expect(security.factors, ['SESSION', 'FACE_VERIFICATION', 'OTP']);
        expect(security.verificationId, 'pver_1');
        expect(security.liveness.method, 'ACTIVE_CHALLENGE');
        expect(security.faceMatch.passed, isTrue);
        expect(security.antiSpoofing.status, 'UNAVAILABLE');
        expect(security.otpVerified, isTrue);
      });

      test('a payee receipt has no security section', () async {
        late http.Request seen;
        final bank = backend((request) async {
          seen = request;
          return reply(jsonEncode(receiptJson(payer: false)), 200);
        });
        final receipt = await bank.receipt('txn_1');
        expect(seen.method, 'GET');
        expect(seen.url.path, '/api/v1/transactions/txn_1/receipt');
        expect(receipt.incoming, isTrue);
        expect(receipt.counterpartyDisplay, 'Alice B.');
        expect(receipt.security, isNull);
      });

      test('wallet history parses debits and credits', () async {
        late http.Request seen;
        final bank = backend((request) async {
          seen = request;
          return reply(
            jsonEncode({
              'items': [
                {
                  'transaction_id': 'txn_2',
                  'reference': 'BEA-CR3D1T00',
                  'type': 'TRANSFER',
                  'direction': 'CREDIT',
                  'amount': '1500.00',
                  'currency': 'DZD',
                  'counterparty_display': 'Bob K.',
                  'note': null,
                  'created_at': '2026-11-28T09:00:00Z',
                  'balance_after': '11500.00',
                },
                {
                  'transaction_id': 'txn_1',
                  'reference': 'BEA-QRP00001',
                  'type': 'QR_PAYMENT',
                  'direction': 'DEBIT',
                  'amount': 2500,
                  'currency': 'DZD',
                  'counterparty_display': 'Supermarché El Amir',
                  'note': 'Courses',
                  'created_at': '2026-11-28T08:00:00Z',
                  'balance_after': '10000.00',
                },
              ],
            }),
            200,
          );
        });
        final items = await bank.walletTransactions();
        expect(seen.url.path, '/api/v1/wallet/transactions');
        expect(seen.url.queryParameters, {'limit': '50'});
        expect(items.map((t) => t.incoming), [true, false]);
        expect(items.first.note, isNull);
        expect(items.last.amount, '2500.00');
        expect(items.last.counterpartyDisplay, 'Supermarché El Amir');
        expect(items.last.balanceAfter, '10000.00');
      });

      test('an unknown history direction is rejected', () async {
        final bank = backend(
          (_) async => reply(
            jsonEncode({
              'items': [
                {
                  'transaction_id': 'txn_1',
                  'reference': 'BEA-1',
                  'type': 'TRANSFER',
                  'direction': 'SIDEWAYS',
                  'amount': '1.00',
                  'currency': 'DZD',
                  'counterparty_display': 'X',
                  'created_at': '2026-11-28T08:00:00Z',
                  'balance_after': '1.00',
                },
              ],
            }),
            200,
          ),
        );
        await expectLater(
          bank.walletTransactions(),
          throwsA(isA<ApiException>()),
        );
      });

      test('receive QR passes the optional amount as a query', () async {
        final queries = <Map<String, String>>[];
        final bank = backend((request) async {
          expect(request.url.path, '/api/v1/wallet/qr');
          queries.add(request.url.queryParameters);
          return reply(
            jsonEncode({
              'qr_payload': 'BEAQR1.abc.def',
              'expires_at': '2026-11-28T10:15:00Z',
              'display_name': 'Alice B.',
              'phone_masked': '+213 6•• •• 45 45',
              'amount': queries.last.isEmpty ? null : '300.00',
              'currency': 'DZD',
            }),
            200,
          );
        });
        final free = await bank.receiveQr();
        final fixed = await bank.receiveQr(amount: '300.00');
        expect(queries, [
          <String, String>{},
          {'amount': '300.00'},
        ]);
        expect(free.amount, isNull);
        expect(free.payload, 'BEAQR1.abc.def');
        expect(free.phoneMasked, '+213 6•• •• 45 45');
        expect(fixed.amount, '300.00');
      });
    });
  });

  group('bank QR routing hint', () {
    String qr(Map<String, Object?> claims) =>
        'BEAQR1.${base64Url.encode(utf8.encode(jsonEncode(claims))).replaceAll('=', '')}.c2ln';

    test('merchant codes are QR payments, personal codes are transfers', () {
      final merchant = readBankQrHint(
        qr({'v': 1, 't': 'M', 'id': 'mch_1', 'a': '2500.00', 'c': 'DZD'}),
      )!;
      expect(merchant.transactionType, TransactionTypes.qrPayment);
      expect(merchant.amount, '2500.00');
      final person = readBankQrHint(
        qr({'v': 1, 't': 'U', 'id': 'usr_1', 'a': null, 'c': 'DZD'}),
      )!;
      expect(person.transactionType, TransactionTypes.transfer);
      expect(person.amount, isNull);
    });

    test('anything else is not routed', () {
      expect(readBankQrHint('BEA-DEMO:EL-AMIR:2500'), isNull);
      expect(readBankQrHint('BEAQR1.not-base64!.sig'), isNull);
      expect(
        readBankQrHint('BEAQR1.${qr({'t': 'X'}).split('.')[1]}.s'),
        isNull,
      );
      expect(readBankQrHint('BEAQR1.only-two'), isNull);
    });
  });

  group('DemoBankBackend pipeline', () {
    test(
      'a high-value phone transfer needs the face step-up and the OTP',
      () async {
        final bank = DemoBankBackend();
        final intent = await bank.createTransactionIntent(
          type: TransactionTypes.transfer,
          recipientPhone: '+213770112233',
          amount: '60000.00',
        );
        expect(intent.riskFlags, containsAll(['HIGH_VALUE', 'NEW_RECIPIENT']));
        expect(intent.counterparty.reference, '+213 7•• •• 22 33');
        expect(
          intent.counterparty.verifiedByBank,
          isFalse,
          reason: 'simulated',
        );
        final challenge = await bank.startIntentFaceVerification(intent.id);
        await bank.uploadPaymentVideo(
          challenge.id,
          RecordedVideo(bytes: Uint8List(1), contentType: 'video/mp4'),
        );
        await expectLater(
          bank.confirmIntent(intent.id, verificationId: challenge.id),
          throwsA(
            isA<ApiException>().having((e) => e.code, 'code', 'OTP_REQUIRED'),
          ),
        );
        final otp = await bank.requestIntentOtp(intent.id);
        final receipt = await bank.confirmIntent(
          intent.id,
          verificationId: challenge.id,
          otp: otp.devCode,
        );
        expect(receipt.security?.otpVerified, isTrue);
        expect((await bank.wallet()).balance, '1188750.00');
        expect(
          (await bank.walletTransactions()).single.reference,
          receipt.reference,
        );
        await expectLater(
          bank.confirmIntent(intent.id, verificationId: challenge.id),
          throwsA(
            isA<ApiException>().having(
              (e) => e.code,
              'code',
              'INTENT_NOT_PENDING',
            ),
          ),
        );
      },
    );

    test('a refused face step-up never executes', () async {
      final bank = DemoBankBackend(failBiometrics: true);
      final intent = await bank.createTransactionIntent(
        type: TransactionTypes.qrPayment,
        qrPayload: DemoBankBackend.demoMerchantQr,
      );
      expect(intent.amount, '2500.00');
      expect(intent.riskFlags, contains('FIXED_AMOUNT_QR'));
      final challenge = await bank.startIntentFaceVerification(intent.id);
      await bank.uploadPaymentVideo(
        challenge.id,
        RecordedVideo(bytes: Uint8List(1), contentType: 'video/mp4'),
      );
      await expectLater(
        bank.confirmIntent(intent.id, verificationId: challenge.id),
        throwsA(
          isA<ApiException>().having(
            (e) => e.code,
            'code',
            'VERIFICATION_NOT_APPROVED',
          ),
        ),
      );
      expect(await bank.walletTransactions(), isEmpty);
    });
  });
}
