import 'dart:convert';
import 'dart:typed_data';

import 'package:bea_mobile/core/bank/api_bank_backend.dart';
import 'package:bea_mobile/core/bank/bank_backend.dart';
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
  });
}
