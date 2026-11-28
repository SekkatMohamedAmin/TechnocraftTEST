import 'dart:convert';
import 'package:flutter/services.dart';

import 'package:bea_mobile/core/bank/bank_backend.dart';
import 'package:bea_mobile/main.dart';
// Keep compatibility with stable Flutter SDKs.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

// Two synthetic one-pixel JPEG captures.
final _jpeg = base64Decode(
  '/9j/4AAQSkZJRgABAQAASABIAAD/4QBMRXhpZgAATU0AKgAAAAgAAYdpAAQAAAABAAAAGgAAAAAAA6ABAAMAAAABAAEAAKACAAQAAAABAAAAAaADAAQAAAABAAAAAQAAAAD/7QA4UGhvdG9zaG9wIDMuMAA4QklNBAQAAAAAAAA4QklNBCUAAAAAABDUHYzZjwCyBOmACZjs+EJ+/8AAEQgAAQABAwEiAAIRAQMRAf/EAB8AAAEFAQEBAQEBAAAAAAAAAAABAgMEBQYHCAkKC//EALUQAAIBAwMCBAMFBQQEAAABfQECAwAEEQUSITFBBhNRYQcicRQygZGhCCNCscEVUtHwJDNicoIJChYXGBkaJSYnKCkqNDU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6g4SFhoeIiYqSk5SVlpeYmZqio6Slpqeoqaqys7S1tre4ubrCw8TFxsfIycrS09TV1tfY2drh4uPk5ebn6Onq8fLz9PX29/j5+v/EAB8BAAMBAQEBAQEBAQEAAAAAAAABAgMEBQYHCAkKC//EALURAAIBAgQEAwQHBQQEAAECdwABAgMRBAUhMQYSQVEHYXETIjKBCBRCkaGxwQkjM1LwFWJy0QoWJDThJfEXGBkaJicoKSo1Njc4OTpDREVGR0hJSlNUVVZXWFlaY2RlZmdoaWpzdHV2d3h5eoKDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uLj5OXm5+jp6vLz9PX29/j5+v/bAEMAAgICAgICAwICAwUDAwMFBgUFBQUGCAYGBgYGCAoICAgICAgKCgoKCgoKCgwMDAwMDA4ODg4ODw8PDw8PDw8PD//bAEMBAgICBAQEBwQEBxALCQsQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEP/dAAQAAf/aAAwDAQACEQMRAD8A+P6KKK9A/hs//9k=',
);
final _back = base64Decode(
  '/9j/4AAQSkZJRgABAQAASABIAAD/4QBMRXhpZgAATU0AKgAAAAgAAYdpAAQAAAABAAAAGgAAAAAAA6ABAAMAAAABAAEAAKACAAQAAAABAAAAAaADAAQAAAABAAAAAQAAAAD/7QA4UGhvdG9zaG9wIDMuMAA4QklNBAQAAAAAAAA4QklNBCUAAAAAABDUHYzZjwCyBOmACZjs+EJ+/8AAEQgAAQABAwEiAAIRAQMRAf/EAB8AAAEFAQEBAQEBAAAAAAAAAAABAgMEBQYHCAkKC//EALUQAAIBAwMCBAMFBQQEAAABfQECAwAEEQUSITFBBhNRYQcicRQygZGhCCNCscEVUtHwJDNicoIJChYXGBkaJSYnKCkqNDU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6g4SFhoeIiYqSk5SVlpeYmZqio6Slpqeoqaqys7S1tre4ubrCw8TFxsfIycrS09TV1tfY2drh4uPk5ebn6Onq8fLz9PX29/j5+v/EAB8BAAMBAQEBAQEBAQEAAAAAAAABAgMEBQYHCAkKC//EALURAAIBAgQEAwQHBQQEAAECdwABAgMRBAUhMQYSQVEHYXETIjKBCBRCkaGxwQkjM1LwFWJy0QoWJDThJfEXGBkaJicoKSo1Njc4OTpDREVGR0hJSlNUVVZXWFlaY2RlZmdoaWpzdHV2d3h5eoKDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uLj5OXm5+jp6vLz9PX29/j5+v/bAEMAAgICAgICAwICAwUDAwMFBgUFBQUGCAYGBgYGCAoICAgICAgKCgoKCgoKCgwMDAwMDA4ODg4ODw8PDw8PDw8PD//bAEMBAgICBAQEBwQEBxALCQsQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEP/dAAQAAf/aAAwDAQACEQMRAD8A/OOiiivtD9EP/9k=',
);
final _video = RecordedVideo(
  bytes: Uint8List.fromList([0, 0, 0, 24, 0x66, 0x74, 0x79, 0x70]),
  contentType: 'video/mp4',
);

class _Upload {
  _Upload(this.side, this.type, this.bytes, this.contentType);
  final DocumentSide side;
  final DocumentType type;
  final Uint8List bytes;
  final String contentType;
}

/// Scripted [BankBackend]: the widgets under test only see this interface.
class FakeBank extends BankBackend {
  FakeBank({
    this.verifyStates = const ['BIOMETRIC_APPROVED'],
    this.stepUp = StepUpStatus.approved,
    this.enrolled = true,
    this.documentMetadata,
  });

  final List<String> verifyStates;
  final StepUpStatus stepUp;
  bool enrolled;
  final Map<String, dynamic>? documentMetadata;

  bool failNextUpload = false;
  int signInCalls = 0, challengeCalls = 0, verifyCalls = 0;
  bool signedIn = false;
  final uploads = <_Upload>[];
  final videos = <RecordedVideo>[];
  Map<String, String>? submitted;
  final verificationRequests = <PaymentRequest>[];
  final authorized = <(PaymentRequest, String)>[];

  @override
  bool get isLive => true;
  @override
  String get userLabel => 'user_a';

  @override
  Future<void> signIn() async {
    signInCalls++;
    signedIn = true;
  }

  @override
  Future<LivenessChallenge> createLoginChallenge(String identifier) async =>
      throw UnsupportedError('Login challenge is not used in this test.');

  @override
  Future<void> uploadLoginVideo(
    String loginVerificationId,
    RecordedVideo video,
  ) async => throw UnsupportedError('Login video is not used in this test.');

  @override
  Future<String> verifyLogin(String loginVerificationId) async =>
      throw UnsupportedError('Login verification is not used in this test.');

  @override
  Future<bool> hasSession() async => signedIn;
  @override
  Future<void> signOut() async => signedIn = false;

  @override
  Future<KycSession> createKycSession() async => const KycSession(
    id: 'kyc_1',
    state: 'CREATED',
    permittedNextActions: ['submit_documents', 'upload_document_image'],
  );

  @override
  Future<KycSession> uploadDocumentImage(
    String sessionId, {
    required DocumentSide side,
    required DocumentType type,
    required Uint8List bytes,
    required String contentType,
  }) async {
    if (failNextUpload) {
      failNextUpload = false;
      throw StateError('Simulated interrupted upload');
    }
    uploads.add(_Upload(side, type, bytes, contentType));
    final done = side == DocumentSide.back || type == DocumentType.passport;
    return KycSession(
      id: sessionId,
      state: done ? 'DOCUMENTS_SUBMITTED' : 'CREATED',
      permittedNextActions: done
          ? const ['issue_liveness_challenge']
          : const ['upload_document_image'],
      documentMetadata: done ? documentMetadata : null,
    );
  }

  @override
  Future<LivenessChallenge> issueLivenessChallenge(String sessionId) async {
    challengeCalls++;
    return LivenessChallenge(
      id: 'lch_$challengeCalls',
      steps: const [ChallengeStep.left, ChallengeStep.right],
      expiresAt: DateTime.now().add(const Duration(minutes: 2)),
    );
  }

  @override
  Future<KycSession> uploadLivenessVideo(
    String sessionId, {
    required String challengeId,
    required RecordedVideo video,
  }) async {
    videos.add(video);
    return KycSession(id: sessionId, state: 'BIOMETRIC_PENDING');
  }

  @override
  Future<KycSession> verifyBiometrics(String sessionId) async {
    final state = verifyStates[verifyCalls.clamp(0, verifyStates.length - 1)];
    verifyCalls++;
    return KycSession(
      id: sessionId,
      state: state,
      reason: state == 'BIOMETRIC_REJECTED' ? 'IDENTITY_MISMATCH' : null,
    );
  }

  @override
  Future<DossierSubmission> submitDossier(
    String sessionId,
    Map<String, String> personalInformation,
  ) async {
    submitted = personalInformation;
    enrolled = true;
    return const DossierSubmission(dossierId: 'dos_1', biometricEnrolled: true);
  }

  @override
  Future<WalletInfo> wallet() async =>
      const WalletInfo(balance: '10000.00', currency: 'DZD', status: 'ACTIVE');

  @override
  Future<List<PaymentRecord>> payments() async => [
    for (final (request, _) in authorized)
      PaymentRecord(
        paymentId: 'pay_1',
        amount: request.amount,
        currency: request.currency,
        recipientReference: request.recipientReference,
        status: 'AUTHORIZED',
        createdAt: DateTime.now(),
      ),
  ];

  @override
  Future<bool> isEnrolled() async => enrolled;

  @override
  Future<LivenessChallenge> createPaymentVerification(
    PaymentRequest request,
  ) async {
    verificationRequests.add(request);
    return LivenessChallenge(
      id: 'pver_1',
      steps: const [ChallengeStep.right, ChallengeStep.left],
      expiresAt: DateTime.now().add(const Duration(minutes: 2)),
    );
  }

  @override
  Future<PaymentStepUpResult> uploadPaymentVideo(
    String verificationId,
    RecordedVideo video,
  ) async {
    videos.add(video);
    return PaymentStepUpResult(status: stepUp, reason: 'IDENTITY_MISMATCH');
  }

  @override
  Future<PaymentAuthorization> authorizePayment(
    PaymentRequest request, {
    required String verificationId,
  }) async {
    authorized.add((request, verificationId));
    return PaymentAuthorization(
      paymentId: 'pay_1',
      status: 'AUTHORIZED',
      reason: 'APPROVED',
      amount: request.amount,
      currency: request.currency,
      recipientReference: request.recipientReference,
      authorizedAt: DateTime.now(),
    );
  }
}

void main() {
  late List<LivenessChallenge> recorded;

  Future<void> start(WidgetTester tester, FakeBank bank) async {
    tester.view.physicalSize = const Size(400, 850);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    recorded = [];
    const channel = MethodChannel('bea/card_text');
    final messenger =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(
      channel,
      (call) async =>
          base64Encode(call.arguments as Uint8List) == base64Encode(_back)
          ? [
              'Adresse: 12 rue du Test',
              'Commune: Commune test',
              'Code postal: 16000',
            ]
          : ['Prénom: Lina', 'Date de naissance: 01.01.1990'],
    );
    addTearDown(() => messenger.setMockMethodCallHandler(channel, null));
    await tester.pumpWidget(
      BeaApp(
        backend: bank,
        capture: CaptureDevices(
          photo: (_, title) async => title.contains('Verso') ? _back : _jpeg,
          challenge: (_, challenge, _) async {
            recorded.add(challenge);
            return _video;
          },
        ),
      ),
    );
    await tester.pump(const Duration(seconds: 3));
    await tester.pumpAndSettle();
  }

  Future<void> signIn(WidgetTester tester) async {
    await tester.tap(find.text('J’ai déjà un compte'));
    await tester.pumpAndSettle();
    await tester.tap(
      find.text('Connexion de démonstration (serveur de développement)'),
    );
    await tester.pumpAndSettle();
  }

  Future<void> tapText(WidgetTester tester, String text) async {
    await tester.ensureVisible(find.text(text));
    await tester.tap(find.text(text));
    await tester.pumpAndSettle();
  }

  Future<void> reachDocument(WidgetTester tester) async {
    await tester.tap(find.textContaining('Commencer'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Passer'));
    await tester.pumpAndSettle();
  }

  Future<void> reachChallenge(WidgetTester tester) async {
    await reachDocument(tester);
    await tapText(tester, 'Capturer le recto');
    expect(
      find.bySemanticsLabel('Recto de la carte d’identité capturé'),
      findsOneWidget,
    );
    await tapText(tester, 'Capturer le verso');
    expect(
      find.bySemanticsLabel('Verso de la carte d’identité capturé'),
      findsOneWidget,
    );
    await tapText(tester, 'Vérifier mes informations');
    expect(find.text('12 rue du Test'), findsOneWidget);
    expect(find.text('Lina'), findsOneWidget);
    await tester.enterText(
      find.byKey(const ValueKey('commune')),
      'Commune corrigée',
    );
    await tester.enterText(find.byKey(const ValueKey('last_name')), 'Test');
    await tester.enterText(find.byKey(const ValueKey('mobile')), '661234567');
    await tester.enterText(
      find.byKey(const ValueKey('email')),
      'test@example.org',
    );
    await tester.ensureVisible(find.byType(Checkbox));
    await tester.pumpAndSettle();
    await tester.tap(find.byType(Checkbox));
    await tester.pump();
    await tapText(tester, 'Recevoir le code');
    await tester.enterText(
      find.byWidgetPredicate(
        (w) =>
            w is TextField && w.decoration?.hintText == 'Code de vérification',
      ),
      '123456',
    );
    await tester.pump();
    await tapText(tester, 'Vérifier le code');
    expect(find.text('Défi de vivacité'), findsOneWidget);
    expect(
      find.textContaining('modèle de démonstration, non validé'),
      findsWidgets,
    );
  }

  testWidgets(
    'failed upload keeps its preview and passport review starts clean',
    (tester) async {
      final bank = FakeBank()..failNextUpload = true;
      await start(tester, bank);
      await reachDocument(tester);
      await tapText(tester, 'Capturer le recto');
      expect(
        find.bySemanticsLabel('Recto de la carte d’identité capturé'),
        findsOneWidget,
      );
      await tapText(tester, 'Réessayer l’envoi');
      expect(bank.uploads.single.bytes, same(_jpeg));
      await tapText(tester, 'Capturer le verso');
      await tapText(tester, 'Vérifier mes informations');
      expect(find.text('12 rue du Test'), findsOneWidget);
      await tester.pageBack();
      await tester.pumpAndSettle();
      await tapText(tester, 'Passeport');
      await tapText(tester, 'Capturer la page identité');
      await tapText(tester, 'Vérifier mes informations');
      expect(find.text('12 rue du Test'), findsNothing);
      expect(find.text('Lina'), findsOneWidget);
      expect(bank.uploads.last.type, DocumentType.passport);
      await tester.ensureVisible(find.byType(Checkbox));
      await tester.pumpAndSettle();
      await tester.tap(find.byType(Checkbox));
      await tester.pump();
      await tapText(tester, 'Recevoir le code');
      expect(find.text('Ce champ est obligatoire.'), findsWidgets);
      expect(bank.challengeCalls, 0);
    },
  );

  testWidgets('sign-in is a labelled development login, not PIN or Face ID', (
    tester,
  ) async {
    final bank = FakeBank();
    await start(tester, bank);
    await tester.tap(find.text('J’ai déjà un compte'));
    await tester.pumpAndSettle();
    expect(find.byTooltip('Se connecter avec Face ID'), findsNothing);
    expect(find.text('Connexion de démonstration'), findsOneWidget);
    expect(
      find.textContaining('ni un code secret ni une authentification'),
      findsOneWidget,
    );
    await tester.tap(
      find.text('Connexion de démonstration (serveur de développement)'),
    );
    await tester.pumpAndSettle();
    expect(bank.signInCalls, 1);
    expect(find.text('Bonjour'), findsOneWidget);
    expect(
      find.textContaining(formatWholeAmount('10000'), findRichText: true),
      findsNothing,
    );
    await tester.tap(find.byTooltip('Afficher le solde'));
    await tester.pumpAndSettle();
    expect(
      find.textContaining(formatWholeAmount('10000'), findRichText: true),
      findsOneWidget,
    );
    expect(find.text('Aucune opération pour le moment.'), findsOneWidget);
    // No sample November data in connected mode.
    expect(find.text('Salaire'), findsNothing);
  });

  testWidgets('document photos are uploaded with their bytes, then approval '
      'submits the dossier', (tester) async {
    final bank = FakeBank();
    await start(tester, bank);
    await reachChallenge(tester);
    expect(bank.uploads.map((u) => u.side), [
      DocumentSide.front,
      DocumentSide.back,
    ]);
    for (final upload in bank.uploads) {
      expect(upload.bytes, upload.side == DocumentSide.front ? _jpeg : _back);
      expect(upload.type, DocumentType.nationalId);
      expect(upload.contentType, 'image/jpeg');
    }
    expect(bank.signInCalls, 1, reason: 'dev session opened for KYC calls');

    await tapText(tester, 'Démarrer le défi');
    expect(recorded.single.steps, [ChallengeStep.left, ChallengeStep.right]);
    expect(bank.videos.single, same(_video));
    expect(bank.submitted?['first_name'], 'Lina');
    expect(bank.submitted?['address_line'], '12 rue du Test');
    expect(bank.submitted?['commune'], 'Commune corrigée');
    expect(bank.submitted?['birth_date'], '01.01.1990');
    expect(bank.submitted?['wilaya'], 'Alger');
    expect(find.textContaining('Dossier dos_1 soumis'), findsOneWidget);
  });

  testWidgets('a rejected verification shows the reason and never submits', (
    tester,
  ) async {
    final bank = FakeBank(verifyStates: const ['BIOMETRIC_REJECTED']);
    await start(tester, bank);
    await reachChallenge(tester);
    await tapText(tester, 'Démarrer le défi');
    expect(find.text('Vérification refusée'), findsOneWidget);
    expect(find.textContaining('ne correspond pas'), findsOneWidget);
    expect(bank.submitted, isNull);
  });

  testWidgets('DOCUMENTS_SUBMITTED asks for a new challenge', (tester) async {
    final bank = FakeBank(
      verifyStates: const ['DOCUMENTS_SUBMITTED', 'BIOMETRIC_APPROVED'],
    );
    await start(tester, bank);
    await reachChallenge(tester);
    await tapText(tester, 'Démarrer le défi');
    expect(find.text('Nouvel essai nécessaire'), findsOneWidget);
    expect(bank.submitted, isNull);
    await tapText(tester, 'Nouveau défi');
    expect(bank.challengeCalls, 2);
    expect(recorded.map((c) => c.id), ['lch_1', 'lch_2']);
    expect(find.textContaining('Dossier dos_1 soumis'), findsOneWidget);
  });

  testWidgets('MANUAL_REVIEW stops on the review screen', (tester) async {
    final bank = FakeBank(verifyStates: const ['MANUAL_REVIEW']);
    await start(tester, bank);
    await reachChallenge(tester);
    await tapText(tester, 'Démarrer le défi');
    expect(find.text('Dossier en cours d’examen'), findsOneWidget);
    expect(bank.submitted, isNull);
  });

  Future<void> reviewTransfer(WidgetTester tester) async {
    await signIn(tester);
    await tester.tap(find.text('Transférer'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Amine Bouzid'));
    await tester.pumpAndSettle();
    await tester.tap(
      find.widgetWithText(TextButton, formatWholeAmount('5000')),
    );
    await tester.pumpAndSettle();
    await tapText(tester, 'Continuer');
    expect(find.text('Touchez pour valider le virement'), findsNothing);
    expect(find.text('Motif (facultatif)'), findsNothing);
  }

  const confirm = 'Confirmer par un défi vidéo (mouvements de tête)';

  testWidgets('an approved step-up authorizes exactly the verified payment', (
    tester,
  ) async {
    final bank = FakeBank();
    await start(tester, bank);
    await reviewTransfer(tester);
    await tapText(tester, confirm);
    final verified = bank.verificationRequests.single;
    expect(verified.toJson(), {
      'amount': '5000.00',
      'currency': 'DZD',
      'recipient_reference': 'VIR:Amine Bouzid:5678',
    });
    expect(recorded.single.id, 'pver_1');
    final (paid, verificationId) = bank.authorized.single;
    expect(paid.toJson(), verified.toJson());
    expect(verificationId, 'pver_1');
    expect(find.text('Virement réussi'), findsOneWidget);
    expect(find.text('pay_1'), findsOneWidget);

    await tester.tap(find.text('Retour à l’accueil'));
    await tester.pumpAndSettle();
    expect(find.text('Transfert à Amine Bouzid'), findsOneWidget);
  });

  for (final (status, message) in const [
    (StepUpStatus.rejected, 'Paiement refusé'),
    (StepUpStatus.retry, 'Vidéo inexploitable'),
  ]) {
    testWidgets(
      'a ${status.name} step-up shows an error and never authorizes',
      (tester) async {
        final bank = FakeBank(stepUp: status);
        await start(tester, bank);
        await reviewTransfer(tester);
        await tapText(tester, confirm);
        expect(find.text(message), findsOneWidget);
        expect(find.textContaining('Aucun montant'), findsOneWidget);
        expect(bank.authorized, isEmpty);
        expect(find.text('Virement réussi'), findsNothing);
      },
    );
  }

  testWidgets('an unenrolled user is sent to account opening, no challenge', (
    tester,
  ) async {
    final bank = FakeBank(enrolled: false);
    await start(tester, bank);
    await signIn(tester);
    expect(find.text('Biométrie non enrôlée'), findsOneWidget);
    await reviewTransferAfterSignIn(tester);
    await tapText(tester, confirm);
    expect(find.text('Biométrie non enrôlée'), findsOneWidget);
    expect(bank.verificationRequests, isEmpty);
    expect(bank.authorized, isEmpty);
    await tester.tap(find.text('Ouvrir un compte'));
    await tester.pumpAndSettle();
    expect(find.text('Scannez le recto de votre pièce'), findsOneWidget);
  });

  testWidgets('document capture happens first and pre-fills info form from OCR and server MRZ', (
    tester,
  ) async {
    final bank = FakeBank(
      documentMetadata: const {
        'mrz_data': {
          'status': 'PARSED',
          'fields': {
            'surname': 'BENALI',
            'given_names': 'NADIA',
            'document_number': '123456789',
            'expiry_date': '330309',
          },
        },
      },
    );
    await start(tester, bank);
    await tester.tap(find.textContaining('Commencer'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Passer'));
    await tester.pumpAndSettle();
    expect(find.text('Scannez le recto de votre pièce'), findsOneWidget);
    await tapText(tester, 'Capturer le recto');
    await tapText(tester, 'Capturer le verso');
    await tapText(tester, 'Vérifier mes informations');
    expect(find.text('Lina'), findsOneWidget); // on-device OCR takes precedence
    expect(find.text('BENALI'), findsOneWidget); // server MRZ fills missing surname
    expect(find.text('123456789'), findsOneWidget);
    expect(find.text('12 rue du Test'), findsOneWidget);
  });
}

Future<void> reviewTransferAfterSignIn(WidgetTester tester) async {
  await tester.tap(find.text('Transférer'));
  await tester.pumpAndSettle();
  await tester.tap(find.text('Amine Bouzid'));
  await tester.pumpAndSettle();
  await tester.tap(find.widgetWithText(TextButton, formatWholeAmount('5000')));
  await tester.pumpAndSettle();
  await tester.ensureVisible(find.text('Continuer'));
  await tester.tap(find.text('Continuer'));
  await tester.pumpAndSettle();
}
