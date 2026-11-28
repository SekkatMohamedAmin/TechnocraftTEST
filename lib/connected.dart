part of 'main.dart';

// Connected mode: the designed screens running against the FastAPI backend
// through [BankBackend]. The API is enabled by default; the design preview
// (empty `API_BASE_URL`) never reaches this code.

typedef PhotoCapturer =
    Future<Uint8List?> Function(BuildContext context, String title);
typedef ChallengeCapturer =
    Future<RecordedVideo?> Function(
      BuildContext context,
      LivenessChallenge challenge,
      String title,
    );

/// Camera seams. `null` uses the real camera screens; tests inject fakes.
class CaptureDevices {
  const CaptureDevices({this.photo, this.challenge});
  final PhotoCapturer? photo;
  final ChallengeCapturer? challenge;
}

/// Server-backed account data shared by the connected screens.
class _Live extends ChangeNotifier {
  _Live(this.bank, this.capture);
  final BankBackend bank;
  final CaptureDevices capture;

  WalletInfo? wallet;
  UserProfile? profile;
  List<PaymentRecord> payments = const [];
  bool? enrolled;
  String? error;
  bool loading = false, sessionExpired = false;

  /// Incremented after each authorized payment so the dashboard can react.
  int revision = 0;
  bool _again = false, _disposed = false;

  static _Live? of(BuildContext context) =>
      context.dependOnInheritedWidgetOfExactType<_LiveScope>()?.notifier;

  /// For event handlers: does not register a dependency.
  static _Live? read(BuildContext context) =>
      context.getInheritedWidgetOfExactType<_LiveScope>()?.notifier;

  void _notify() {
    if (!_disposed) notifyListeners();
  }

  @override
  void dispose() {
    _disposed = true;
    super.dispose();
  }

  /// Account opening needs an anonymous onboarding token before the first KYC call.
  Future<void> ensureSession() async {
    if (!await bank.hasSession()) await bank.startOnboardingSession();
  }

  Future<void> refresh() async {
    if (loading) {
      _again = true;
      return;
    }
    loading = true;
    error = null;
    _notify();
    try {
      wallet = await bank.wallet();
      payments = await bank.payments();
      enrolled = await bank.isEnrolled();
      try {
        profile = await bank.me();
      } on ApiException {
        // Optional profile lookup; keep wallet/payments functional.
      }
    } on ApiException catch (e) {
      error = e.message;
    } finally {
      loading = false;
      _notify();
    }
    if (_again) {
      _again = false;
      await refresh();
    }
  }

  void paymentAuthorized() {
    revision++;
    unawaited(refresh());
  }

  void clear() {
    wallet = null;
    payments = const [];
    enrolled = null;
    error = null;
    _notify();
  }

  List<Operation> get operations => [
    for (final p in payments)
      if (p.authorized)
        operationFromPayment(
          paymentId: p.paymentId,
          amount: p.amount,
          recipientReference: p.recipientReference,
          when: p.authorizedAt ?? p.createdAt,
        ),
  ];

  int get rejectedCount => payments.where((p) => !p.authorized).length;

  int get availableWhole =>
      int.tryParse(wallet?.balance.split('.').first ?? '') ?? 0;

  Future<Uint8List?> takePhoto(BuildContext context, String title) =>
      capture.photo?.call(context, title) ??
      open<Uint8List>(context, _PhotoCapture(title: title));

  Future<RecordedVideo?> recordChallenge(
    BuildContext context,
    LivenessChallenge challenge,
    String title, {
    GuideFrameCallback? onGuideFrame,
    LivenessGuidanceSession? guidanceSession,
  }) =>
      capture.challenge?.call(context, challenge, title) ??
      ChallengeRecorder.record(
        context,
        challenge,
        title: title,
        onGuideFrame: onGuideFrame,
        guidanceSession: guidanceSession,
      );
}

class _LiveScope extends InheritedNotifier<_Live> {
  const _LiveScope({required _Live live, required super.child})
    : super(notifier: live);
}

/// Available whole DZD for the amount screens, from the server when connected.
int availableBalance(BuildContext context) =>
    _Live.of(context)?.availableWhole ?? _DemoWalletScope.of(context).available;

/// `"10000.50"` → `"10 000,50"`.
String formatDecimalAmount(String decimal) {
  final parts = decimal.split('.');
  final cents = parts.length > 1 ? parts[1].padRight(2, '0') : '00';
  return '${formatWholeAmount(parts.first)},${cents.substring(0, 2)}';
}

const _months = [
  'janvier',
  'février',
  'mars',
  'avril',
  'mai',
  'juin',
  'juillet',
  'août',
  'septembre',
  'octobre',
  'novembre',
  'décembre',
];

String formatDay(DateTime date, {DateTime? now}) {
  final today = now ?? DateTime.now();
  final day = DateTime(date.year, date.month, date.day);
  final diff = DateTime(today.year, today.month, today.day).difference(day);
  if (diff.inDays == 0) return 'Aujourd’hui';
  if (diff.inDays == 1) return 'Hier';
  final label = '${date.day} ${_months[date.month - 1]}';
  return date.year == today.year ? label : '$label ${date.year}';
}

String formatDate(DateTime date) =>
    '${date.day} ${_months[date.month - 1]} ${date.year}';

/// `recipient_reference` encodes what the design needs to show the payment
/// again from history: `QR:<merchant>` or `VIR:<name>:<last 4 digits>`.
String recipientReference({required String name, String? last}) {
  final clean = name.replaceAll(':', ' ').trim();
  final short = clean.length > 100 ? clean.substring(0, 100) : clean;
  return last == null ? 'QR:$short' : 'VIR:$short:$last';
}

Operation operationFromPayment({
  required String paymentId,
  required String amount,
  required String recipientReference,
  required DateTime when,
  String memo = '',
}) {
  final parts = recipientReference.split(':');
  final merchant = parts.first == 'QR' && parts.length >= 2;
  final transfer = parts.first == 'VIR' && parts.length >= 3;
  final name = merchant || transfer ? parts[1] : recipientReference;
  final local = when.toLocal();
  return Operation(
    merchant ? name : 'Transfert à $name',
    merchant ? 'Paiement QR' : 'Virement émis',
    '${local.hour.toString().padLeft(2, '0')}:${local.minute.toString().padLeft(2, '0')}',
    formatDay(local),
    formatDecimalAmount(amount),
    merchant ? Icons.shopping_cart_outlined : Icons.north_east,
    type: merchant ? 'Paiement marchand' : 'Virement émis',
    party: transfer ? '$name · Compte •••• ${parts[2]}' : name,
    novemberDay: local.day,
    reference: paymentId,
    memo: memo,
    date: local,
  );
}

String _biometricReason(String? reason) => switch (reason) {
  'LIVENESS_CHALLENGE_FAILED' =>
    'Les mouvements de tête demandés n’ont pas été reconnus dans la vidéo.',
  'IDENTITY_MISMATCH' =>
    'Le visage filmé ne correspond pas au visage de référence.',
  'PASSIVE_LIVENESS_FAILED' =>
    'La détection anti-fraude a jugé la capture non vivante (photo, écran ?). Réessayez face à la caméra.',
  'PAD_UNAVAILABLE' =>
    'Le contrôle anti-fraude est momentanément indisponible. Réessayez plus tard.',
  'PAD_REQUIRED' =>
    'La politique du serveur n’autorise pas de décision automatique pour le moment.',
  null || '' => 'Le serveur a refusé la vérification.',
  _ => 'Le serveur a refusé la vérification (motif : $reason).',
};

const _honestLiveness =
    'Contrôle de vivacité décidé par le serveur : mouvements de tête + détection '
    'anti-fraude passive si activée sur le serveur (modèle de démonstration, non '
    'validé). Ne protège pas '
    'contre toutes les attaques (vidéo rejouée, masques).';

enum _BioPhase { intro, working, retry, rejected, review, failed }

class _ConnectedBiometric extends StatefulWidget {
  const _ConnectedBiometric({
    required this.sessionId,
    required this.personalInformation,
  });
  final String? sessionId;
  final Map<String, String> personalInformation;
  @override
  State<_ConnectedBiometric> createState() => _ConnectedBiometricState();
}

class _ConnectedBiometricState extends State<_ConnectedBiometric> {
  _BioPhase phase = _BioPhase.intro;
  String status = '';
  String? message;

  /// Offer a fresh account opening (expired or terminal session).
  bool restart = false;
  bool approved = false;

  void show(_BioPhase next, {String? text, bool restartFlow = false}) {
    if (!mounted) return;
    setState(() {
      phase = next;
      message = text;
      restart = restartFlow;
    });
  }

  void working(String text) {
    if (mounted) {
      setState(() {
        phase = _BioPhase.working;
        status = text;
      });
    }
  }

  Future<void> run() async {
    final live = _Live.read(context)!;
    final bank = live.bank;
    final id = widget.sessionId;
    if (id == null) {
      show(
        _BioPhase.failed,
        text: 'Aucun dossier en cours. Recommencez l’ouverture de compte.',
        restartFlow: true,
      );
      return;
    }
    final previous = phase;
    try {
      if (approved) {
        await submitApproved(live, id);
        return;
      }
      working('Génération du défi par le serveur…');
      final challenge = await bank.issueLivenessChallenge(id);
      if (!mounted) return;
      final guidance = await bank.openKycGuidanceSession(id);
      final RecordedVideo? video;
      try {
        if (!mounted) return;
        video = await live.recordChallenge(
          context,
          challenge,
          'Défi de vivacité',
          guidanceSession: guidance,
          onGuideFrame: (targetStep, jpegBytes) => bank.guideLivenessFrame(
            id,
            targetStep: targetStep,
            jpegBytes: jpegBytes,
          ),
        );
      } finally {
        await guidance?.close();
      }
      if (video == null) {
        show(
          previous == _BioPhase.intro ? _BioPhase.intro : _BioPhase.retry,
          text: 'Enregistrement annulé. Un nouveau défi sera généré.',
        );
        return;
      }
      working('Envoi de la vidéo…');
      await bank.uploadLivenessVideo(
        id,
        challengeId: challenge.id,
        video: video,
      );
      working('Analyse biométrique sur le serveur…');
      final result = await bank.verifyBiometrics(id);
      switch (result.state) {
        case 'BIOMETRIC_APPROVED':
          approved = true;
          if (mounted) await submitApproved(live, id);
        case 'BIOMETRIC_REJECTED':
          show(
            _BioPhase.rejected,
            text: _biometricReason(result.reason),
            restartFlow: true,
          );
        case 'DOCUMENTS_SUBMITTED':
          show(
            _BioPhase.retry,
            text:
                'La vidéo n’a pas permis de conclure (cadrage, lumière ou mouvement). '
                'Un nouveau défi va être généré.',
          );
        case 'MANUAL_REVIEW':
          show(_BioPhase.review);
        default:
          show(
            _BioPhase.failed,
            text: 'État de dossier inattendu : ${result.state}.',
            restartFlow: true,
          );
      }
    } on ApiException catch (e) {
      if (e.code == 'LIVENESS_ATTEMPTS_EXHAUSTED') {
        show(_BioPhase.review, text: e.message);
      } else {
        show(
          _BioPhase.failed,
          text: e.message,
          restartFlow: e.statusCode == 410 || e.code == 'SESSION_EXPIRED',
        );
      }
    } catch (_) {
      show(
        _BioPhase.failed,
        text: 'La connexion a été interrompue. Réessayez.',
      );
    }
  }

  Future<void> submitApproved(_Live live, String id) async {
    working('Enregistrement du dossier…');
    final dossier = await live.bank.submitDossier(
      id,
      widget.personalInformation,
    );
    unawaited(live.refresh());
    if (!mounted) return;
    Navigator.pushAndRemoveUntil(
      context,
      MaterialPageRoute<void>(
        builder: (_) => AccountReady(
          dossierId: dossier.dossierId,
          enrolled: dossier.biometricEnrolled,
          customerNumber: dossier.customerNumber,
        ),
      ),
      (route) => route.isFirst,
    );
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: phase != _BioPhase.working,
    child: Scaffold(
      backgroundColor: paper,
      appBar: AppBar(
        actions: const [beaHeaderLogo],
        centerTitle: true,
        automaticallyImplyLeading: phase != _BioPhase.working,
        title: const Text(
          'Vérification biométrique',
          style: TextStyle(fontSize: 16, color: ink),
        ),
      ),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(24),
          children: [
            const LinearProgressIndicator(value: 1, color: teal),
            const SizedBox(height: 22),
            eyebrow('ÉTAPE 4 SUR 4'),
            const SizedBox(height: 10),
            ...switch (phase) {
              _BioPhase.failed when approved => [
                heading('Enregistrement du dossier interrompu'),
                const SizedBox(height: 12),
                caption(message ?? 'Réessayez dans un instant.'),
                const SizedBox(height: 20),
                FilledButton(
                  onPressed: restart ? () => Navigator.pop(context, true) : run,
                  child: Text(
                    restart
                        ? 'Recommencer l’ouverture de compte'
                        : 'Réessayer l’enregistrement',
                  ),
                ),
              ],
              _BioPhase.working => [
                heading('Vérification en cours'),
                const SizedBox(height: 24),
                const Center(child: CircularProgressIndicator(color: teal)),
                const SizedBox(height: 18),
                Center(child: caption(status)),
              ],
              _BioPhase.rejected => [
                heading('Vérification refusée'),
                const SizedBox(height: 8),
                caption(message ?? ''),
                const SizedBox(height: 24),
                FilledButton(
                  onPressed: () => Navigator.pop(context, true),
                  child: const Text('Recommencer l’ouverture de compte'),
                ),
              ],
              _BioPhase.review => [
                heading('Dossier en cours d’examen'),
                const SizedBox(height: 8),
                caption(
                  message ??
                      'Le serveur n’a pas pu décider automatiquement. Votre dossier est transmis pour un examen manuel ; aucun paiement ne pourra être confirmé par biométrie d’ici là.',
                ),
                const SizedBox(height: 24),
                FilledButton(
                  onPressed: () =>
                      Navigator.popUntil(context, (route) => route.isFirst),
                  child: const Text('Retour à l’accueil'),
                ),
              ],
              _ => [
                heading(
                  phase == _BioPhase.retry
                      ? 'Nouvel essai nécessaire'
                      : phase == _BioPhase.failed
                      ? 'Vérification interrompue'
                      : 'Défi de vivacité',
                ),
                const SizedBox(height: 8),
                caption(
                  'Le serveur vous demande une courte suite de mouvements de tête. '
                  'Filmez-vous avec la caméra avant en suivant les consignes affichées.',
                ),
                const SizedBox(height: 16),
                panel(
                  Row(
                    children: [
                      roundIcon(Icons.verified_user_outlined),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Text(
                          _honestLiveness,
                          style: const TextStyle(fontSize: 12.5, height: 1.5),
                        ),
                      ),
                    ],
                  ),
                ),
                if (message != null) ...[
                  const SizedBox(height: 16),
                  Semantics(
                    liveRegion: true,
                    child: Text(
                      message!,
                      style: const TextStyle(color: Color(0xffa73539)),
                    ),
                  ),
                ],
                const SizedBox(height: 24),
                FilledButton.icon(
                  icon: assetIcon('camera', color: Colors.white),
                  label: Text(
                    phase == _BioPhase.intro
                        ? 'Démarrer le défi'
                        : 'Nouveau défi',
                  ),
                  onPressed: phase == _BioPhase.failed && restart ? null : run,
                ),
                if (restart) ...[
                  const SizedBox(height: 10),
                  OutlinedButton(
                    onPressed: () => Navigator.pop(context, true),
                    child: const Text('Recommencer l’ouverture de compte'),
                  ),
                ],
              ],
            },
          ],
        ),
      ),
    ),
  );
}

Future<void> _explainNotEnrolled(BuildContext context) async {
  final start = await bankPrompt(
    context,
    title: 'Biométrie non enrôlée',
    body:
        'Enregistrez votre visage lors de l’ouverture de compte pour pouvoir confirmer vos paiements par un défi vidéo.',
    action: 'Ouvrir un compte',
    icon: Icons.face_retouching_natural,
  );
  if (start && context.mounted) await open(context, const AccountOpening());
}

/// Payment step-up (API §8.3–8.5): fresh head-turn challenge → server
/// decision → authorize the SAME amount/currency/recipient. Returns the
/// operation to show on success, `null` otherwise (an explanation was shown).
Future<Operation?> _payWithStepUp(
  BuildContext context,
  _Live live,
  PaymentRequest request, {
  String memo = '',
}) async {
  final bank = live.bank;
  try {
    if (!await bank.isEnrolled()) {
      if (context.mounted) await _explainNotEnrolled(context);
      return null;
    }
    final challenge = await bank.createPaymentVerification(request);
    if (!context.mounted) return null;
    final guidance = await bank.openPaymentGuidanceSession(challenge.id);
    final RecordedVideo? video;
    try {
      if (!context.mounted) return null;
      video = await live.recordChallenge(
        context,
        challenge,
        'Vérification du paiement',
        guidanceSession: guidance,
      );
    } finally {
      await guidance?.close();
    }
    if (video == null || !context.mounted) return null;
    final result = await bank.uploadPaymentVideo(challenge.id, video);
    if (!context.mounted) return null;
    switch (result.status) {
      case StepUpStatus.approved:
        break;
      case StepUpStatus.rejected:
        await info(
          context,
          'Paiement refusé',
          '${_biometricReason(result.reason)} Aucun montant n’a été débité.',
        );
        return null;
      case StepUpStatus.retry:
        await info(
          context,
          'Vidéo inexploitable',
          'La vidéo n’a pas pu être analysée (durée, lumière ou cadrage). '
              'Confirmez à nouveau pour recevoir un nouveau défi. Aucun montant n’a été débité.',
        );
        return null;
    }
    final auth = await bank.authorizePayment(
      request,
      verificationId: challenge.id,
    );
    if (!auth.authorized) {
      unawaited(live.refresh());
      if (context.mounted) {
        await info(
          context,
          'Paiement refusé',
          'Le serveur a refusé le paiement (motif : ${auth.reason}).',
        );
      }
      return null;
    }
    live.paymentAuthorized();
    return operationFromPayment(
      paymentId: auth.paymentId,
      amount: auth.amount,
      recipientReference: auth.recipientReference,
      when: auth.authorizedAt ?? DateTime.now(),
      memo: memo,
    );
  } on ApiException catch (e) {
    if (!context.mounted) return null;
    if (e.code == 'BIOMETRIC_NOT_ENROLLED') {
      await _explainNotEnrolled(context);
    } else {
      await info(context, 'Opération impossible', e.message);
    }
    return null;
  }
}
