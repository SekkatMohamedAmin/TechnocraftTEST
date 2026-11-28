part of 'main.dart';

// Connected transaction pipeline (API §12, DEC-025): intent → server review →
// face step-up bound to the intent → OTP when the server requires it →
// atomic execution → receipt. Every name, amount, flag and check shown here
// comes from the server response; nothing is "verified" on the client.

/// Short French text for the pipeline's error codes (§12.3–12.7). Unknown
/// codes keep the API client's safe message.
String _transactionMessage(ApiException e) => switch (e.code) {
  'INVALID_PHONE_NUMBER' =>
    'Numéro de mobile invalide : indiquez un mobile algérien (05, 06 ou 07).',
  'RECIPIENT_NOT_FOUND' => 'Aucun client BEA n’utilise ce numéro.',
  'TOO_MANY_RECIPIENT_LOOKUPS' =>
    'Trop de numéros inconnus. Réessayez dans une heure.',
  'SELF_TRANSFER_NOT_ALLOWED' =>
    'Vous ne pouvez pas vous envoyer de l’argent à vous-même.',
  'RECIPIENT_UNAVAILABLE' =>
    'Ce bénéficiaire ne peut pas recevoir de virement pour le moment.',
  'MERCHANT_UNAVAILABLE' =>
    'Ce marchand ne peut pas recevoir de paiement pour le moment.',
  'QR_TYPE_MISMATCH' => 'Ce QR ne correspond pas à ce type d’opération.',
  'QR_INVALID' => 'QR non reconnu.',
  'QR_SIGNATURE_INVALID' =>
    'QR non authentique : signature de la banque invalide.',
  'QR_EXPIRED' => 'Ce QR a expiré. Demandez-en un nouveau.',
  'UNSUPPORTED_CURRENCY' => 'Devise non prise en charge.',
  'AMOUNT_MISMATCH' => 'Le montant ne correspond pas à celui du QR.',
  'AMOUNT_REQUIRED' => 'Indiquez un montant.',
  'INVALID_AMOUNT' => 'Montant invalide.',
  'AMOUNT_ABOVE_LIMIT' =>
    'Montant supérieur au plafond autorisé par opération.',
  'DAILY_LIMIT_EXCEEDED' => 'Plafond de vos opérations sur 24 h atteint.',
  'VELOCITY_LIMIT_EXCEEDED' =>
    'Trop d’opérations en peu de temps. Réessayez dans quelques minutes.',
  'INSUFFICIENT_BALANCE' => 'Solde insuffisant pour cette opération.',
  'BIOMETRIC_NOT_ENROLLED' =>
    'Aucun visage n’est enrôlé pour ce compte : ouvrez un compte pour enregistrer votre biométrie.',
  'WALLET_INACTIVE' => 'Votre portefeuille est inactif.',
  'ACCOUNT_NOT_ACTIVE' =>
    'Votre compte ne peut pas encore effectuer d’opérations.',
  'INTENT_NOT_FOUND' => 'Opération introuvable.',
  'INTENT_NOT_PENDING' => 'Cette opération a déjà été traitée ou annulée.',
  'INTENT_EXPIRED' => 'L’opération a expiré. Recommencez.',
  'OTP_REQUIRED' => 'Le code de confirmation est requis. Demandez un code.',
  'OTP_EXPIRED' => 'Le code a expiré. Demandez un nouveau code.',
  'OTP_INVALID' => 'Code incorrect.',
  'OTP_ATTEMPTS_EXCEEDED' => 'Trop de codes erronés : l’opération est annulée.',
  'OTP_NOT_REQUIRED' => 'Cette opération ne demande pas de code.',
  'OTP_DELIVERY_UNAVAILABLE' =>
    'Aucun canal d’envoi de code n’est disponible sur ce serveur : l’opération ne peut pas être confirmée.',
  'VERIFICATION_SESSION_NOT_FOUND' =>
    'Vérification faciale introuvable. Recommencez le défi.',
  'VERIFICATION_NOT_APPROVED' =>
    'La vérification faciale n’a pas été approuvée.',
  'VERIFICATION_PAYMENT_MISMATCH' =>
    'La vérification faciale ne correspond pas à cette opération. Recommencez le défi.',
  'VERIFICATION_EXPIRED_STALE' ||
  'VERIFICATION_EXPIRED' ||
  'VERIFICATION_SESSION_EXPIRED' =>
    'La vérification faciale est trop ancienne. Recommencez le défi.',
  'VERIFICATION_SESSION_ALREADY_CONSUMED' =>
    'Cette vérification faciale a déjà été utilisée. Recommencez le défi.',
  'TRANSACTION_NOT_FOUND' => 'Reçu introuvable.',
  _ => e.message,
};

/// The intent can no longer be confirmed: offer only a way back.
bool _closesIntent(String code) => const {
  'INTENT_NOT_FOUND',
  'INTENT_NOT_PENDING',
  'INTENT_EXPIRED',
  'OTP_ATTEMPTS_EXCEEDED',
  'OTP_DELIVERY_UNAVAILABLE',
  'INSUFFICIENT_BALANCE',
  'RECIPIENT_UNAVAILABLE',
  'MERCHANT_UNAVAILABLE',
  'AMOUNT_ABOVE_LIMIT',
  'DAILY_LIMIT_EXCEEDED',
  'VELOCITY_LIMIT_EXCEEDED',
  'WALLET_INACTIVE',
  'ACCOUNT_NOT_ACTIVE',
}.contains(code);

/// The approved face step-up cannot be used: a new challenge is needed.
bool _needsNewFace(String code) => code.startsWith('VERIFICATION_');

String _riskFlagLabel(String flag) => switch (flag) {
  'NEW_RECIPIENT' => 'Nouveau bénéficiaire',
  'HIGH_VALUE' => 'Montant élevé : code de confirmation requis',
  'FIXED_AMOUNT_QR' => 'Montant fixé par le QR',
  _ => 'Contrôle supplémentaire de la banque ($flag)',
};

IconData _riskFlagIcon(String flag) => switch (flag) {
  'NEW_RECIPIENT' => Icons.person_add_alt_outlined,
  'HIGH_VALUE' => Icons.pin_outlined,
  'FIXED_AMOUNT_QR' => Icons.qr_code_2,
  _ => Icons.info_outline,
};

String _factorLabel(String factor) => switch (factor) {
  TransactionFactors.face =>
    'Vérification faciale (défi de mouvements de tête)',
  TransactionFactors.otp => 'Code de confirmation à 6 chiffres',
  TransactionFactors.session => 'Session bancaire authentifiée',
  _ => factor,
};

/// `770112233` → `+213 770 11 22 33`.
String formatPhone(String national) {
  final d = national.replaceAll(' ', '');
  if (d.length != 9) return '+213 $national';
  return '+213 ${d.substring(0, 3)} ${d.substring(3, 5)} ${d.substring(5, 7)} ${d.substring(7)}';
}

String _clock(DateTime when) {
  final local = when.toLocal();
  return '${local.hour.toString().padLeft(2, '0')}:${local.minute.toString().padLeft(2, '0')}';
}

/// Creates the server intent and opens its review. Returns `true` when the
/// review is shown; otherwise an explanation was displayed.
Future<bool> _payWithIntent(
  BuildContext context,
  _Live live, {
  required String type,
  String? qrPayload,
  String? recipientPhone,
  String? amount,
  String? note,
  bool replace = false,
}) async {
  final TransactionIntent intent;
  try {
    intent = await live.bank.createTransactionIntent(
      type: type,
      qrPayload: qrPayload,
      recipientPhone: recipientPhone,
      amount: amount,
      note: note,
    );
  } on ApiException catch (e) {
    if (!context.mounted) return false;
    if (e.code == 'BIOMETRIC_NOT_ENROLLED') {
      await _explainNotEnrolled(context);
    } else {
      await info(context, 'Opération impossible', _transactionMessage(e));
    }
    return false;
  }
  if (!context.mounted) return false;
  final navigator = Navigator.of(context);
  final route = _bankRoute<void>(context, _IntentReview(intent: intent));
  unawaited(replace ? navigator.pushReplacement(route) : navigator.push(route));
  return true;
}

class _IntentReview extends StatefulWidget {
  const _IntentReview({required this.intent});
  final TransactionIntent intent;
  @override
  State<_IntentReview> createState() => _IntentReviewState();
}

class _IntentReviewState extends State<_IntentReview> {
  /// Last server decision on the face video.
  PaymentStepUpResult? result;

  /// Approved step-up for this intent, waiting for the OTP / execution.
  String? verificationId;
  bool busy = false;

  /// The server will not execute this intent any more.
  bool closed = false;
  String status = '';
  String? error;

  /// The verification result / error, scrolled into view when it changes.
  final outcomeKey = GlobalKey();

  TransactionIntent get intent => widget.intent;
  bool get merchant => intent.counterparty.merchant;

  /// Shows a new result or error, which may sit below the fold.
  void reveal(VoidCallback change) {
    setState(change);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final target = outcomeKey.currentContext;
      if (!mounted || target == null || !target.mounted) return;
      Scrollable.ensureVisible(
        target,
        duration: motionDuration(context),
        curve: Curves.easeOutCubic,
      );
    });
  }

  void working(String text) => setState(() {
    busy = true;
    status = text;
    error = null;
  });

  /// [outcomeUnknown]: the confirmation got no server answer (network,
  /// timeout), so it may have been executed.
  void fail(ApiException e, {bool outcomeUnknown = false}) {
    if (!mounted) return;
    // An earlier, unanswered confirmation may have executed this intent.
    final maybeExecuted = outcomeUnknown || e.code == 'INTENT_NOT_PENDING';
    reveal(() {
      busy = false;
      closed = closed || _closesIntent(e.code);
      if (_needsNewFace(e.code)) verificationId = null;
      error = outcomeUnknown
          ? '${_transactionMessage(e)} Le résultat de l’opération est inconnu : consultez l’historique avant de réessayer.'
          : maybeExecuted
          ? '${_transactionMessage(e)} Consultez l’historique.'
          : '${_transactionMessage(e)} Aucun montant n’a été débité.';
    });
    if (maybeExecuted) unawaited(_Live.read(context)?.refresh());
  }

  Future<void> verifyFace() async {
    final live = _Live.read(context);
    if (live == null || busy || closed) return;
    working('Génération du défi par le serveur…');
    try {
      final challenge = await live.bank.startIntentFaceVerification(intent.id);
      if (!mounted) return;
      // Live AI head-turn coaching (DEC-023); the intent's step-up is a normal
      // `pver_` verification, so the payment guidance endpoint serves it.
      final guidance = await live.bank.openPaymentGuidanceSession(challenge.id);
      final RecordedVideo? video;
      try {
        if (!mounted) return;
        video = await live.recordChallenge(
          context,
          challenge,
          'Vérification de l’opération',
          guidanceSession: guidance,
        );
      } finally {
        await guidance?.close();
      }
      if (!mounted) return;
      if (video == null) {
        reveal(() {
          busy = false;
          error = 'Enregistrement annulé. Aucun montant n’a été débité.';
        });
        return;
      }
      working('Analyse biométrique sur le serveur…');
      final outcome = await live.bank.uploadPaymentVideo(challenge.id, video);
      if (!mounted) return;
      reveal(() {
        busy = false;
        result = outcome;
        verificationId = outcome.status == StepUpStatus.approved
            ? challenge.id
            : null;
      });
      if (verificationId != null) await complete();
    } on ApiException catch (e) {
      if (e.code == 'BIOMETRIC_NOT_ENROLLED' && mounted) {
        setState(() => busy = false);
        await _explainNotEnrolled(context);
        return;
      }
      fail(e);
    }
  }

  /// OTP when the server asked for it, then the atomic execution.
  Future<void> complete() async {
    final live = _Live.read(context);
    final id = verificationId;
    if (live == null || id == null || busy || closed) return;
    final bank = live.bank;
    final TransactionReceipt receipt;
    if (intent.needsOtp) {
      working('Envoi du code de confirmation…');
      final OtpChallenge otp;
      try {
        otp = await bank.requestIntentOtp(intent.id);
      } on ApiException catch (e) {
        fail(e);
        return;
      }
      if (!mounted) return;
      setState(() => busy = false);
      final outcome = await showDialog<Object>(
        context: context,
        barrierDismissible: false,
        builder: (_) => _OtpDialog(
          initial: otp,
          resend: () => bank.requestIntentOtp(intent.id),
          confirm: (code) =>
              bank.confirmIntent(intent.id, verificationId: id, otp: code),
        ),
      );
      if (!mounted) return;
      switch (outcome) {
        case final TransactionReceipt done:
          receipt = done;
        case final ApiException e:
          fail(e, outcomeUnknown: e.statusCode == 0);
          return;
        default:
          // Cancelled: the approved face step-up stays usable for a while.
          return;
      }
    } else {
      working('Exécution sécurisée par la banque…');
      try {
        receipt = await bank.confirmIntent(intent.id, verificationId: id);
      } on ApiException catch (e) {
        fail(e, outcomeUnknown: e.statusCode == 0);
        return;
      }
    }
    if (!mounted) return;
    live.paymentAuthorized();
    if (!receipt.completed) {
      reveal(() {
        busy = false;
        closed = true;
        error =
            'Statut renvoyé par le serveur : ${receipt.status}. Consultez l’historique.';
      });
      return;
    }
    HapticFeedback.lightImpact();
    Navigator.of(context).pushAndRemoveUntil(
      MaterialPageRoute(
        builder: (_) => _DemoSuccess(
          item: operationFromReceipt(receipt),
          merchant: merchant,
          receipt: receipt,
        ),
      ),
      (route) => route.isFirst,
    );
  }

  String get action {
    if (busy) return status;
    if (verificationId != null) {
      return intent.needsOtp
          ? 'Saisir le code de confirmation'
          : 'Confirmer l’opération';
    }
    return result == null
        ? 'Confirmer par un défi vidéo (mouvements de tête)'
        : 'Nouveau défi vidéo (mouvements de tête)';
  }

  @override
  Widget build(BuildContext context) {
    final party = intent.counterparty;
    return PopScope(
      canPop: !busy,
      child: Scaffold(
        backgroundColor: paper,
        appBar: AppBar(
          actions: const [beaHeaderLogo],
          centerTitle: true,
          automaticallyImplyLeading: !busy,
          title: Text(
            merchant ? 'Paiement par QR' : 'Confirmation',
            style: const TextStyle(fontSize: 16, color: ink),
          ),
        ),
        body: SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(24, 16, 24, 12),
            child: Column(
              children: [
                Expanded(
                  child: ListView(
                    children: [
                      panel(
                        Column(
                          children: [
                            roundIcon(
                              merchant
                                  ? Icons.storefront_outlined
                                  : Icons.person_outline,
                            ),
                            const SizedBox(height: 12),
                            caption(merchant ? 'Marchand' : 'Bénéficiaire'),
                            const SizedBox(height: 4),
                            heading(party.displayName, size: 22),
                            if (party.reference != null)
                              caption(party.reference!),
                            if (party.verifiedByBank) ...[
                              const SizedBox(height: 10),
                              const _Verified('Vérifié par la banque'),
                            ],
                            const SizedBox(height: 18),
                            Container(
                              width: double.infinity,
                              padding: const EdgeInsets.all(18),
                              decoration: BoxDecoration(
                                color: const Color(0xffeef4fa),
                                borderRadius: BorderRadius.circular(16),
                              ),
                              child: Column(
                                children: [
                                  caption(
                                    merchant ? 'Montant' : 'Vous envoyez',
                                  ),
                                  const SizedBox(height: 6),
                                  FittedBox(
                                    child: heading(
                                      '${formatDecimalAmount(intent.amount)} ${intent.currency}',
                                      size: 32,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                            const SizedBox(height: 12),
                            if (intent.note != null) ...[
                              detailRow('Motif', intent.note!),
                              const Divider(height: 1),
                            ],
                            detailRow(
                              merchant ? 'Compte débité' : 'Depuis',
                              'Compte Courant',
                            ),
                            const Divider(height: 1),
                            detailRow('Frais', '0,00 DZD'),
                            const Divider(height: 1),
                            detailRow(
                              'Valable jusqu’à',
                              _clock(intent.expiresAt),
                            ),
                          ],
                        ),
                      ),
                      if (intent.riskFlags.isNotEmpty) ...[
                        const SizedBox(height: 16),
                        eyebrow('CONTRÔLES DE LA BANQUE'),
                        const SizedBox(height: 8),
                        panel(
                          Column(
                            children: [
                              for (final flag in intent.riskFlags)
                                _InfoLine(
                                  _riskFlagIcon(flag),
                                  _riskFlagLabel(flag),
                                ),
                            ],
                          ),
                          padding: const EdgeInsets.symmetric(
                            horizontal: 16,
                            vertical: 8,
                          ),
                        ),
                      ],
                      const SizedBox(height: 16),
                      eyebrow('SÉCURITÉ DEMANDÉE PAR LA BANQUE'),
                      const SizedBox(height: 8),
                      panel(
                        Column(
                          children: [
                            for (final factor in intent.requiredFactors)
                              _InfoLine(
                                factor == TransactionFactors.otp
                                    ? Icons.pin_outlined
                                    : Icons.face_retouching_natural,
                                _factorLabel(factor),
                              ),
                          ],
                        ),
                        padding: const EdgeInsets.symmetric(
                          horizontal: 16,
                          vertical: 8,
                        ),
                      ),
                      if (result != null || error != null)
                        Column(
                          key: outcomeKey,
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            if (result case final outcome?) ...[
                              const SizedBox(height: 16),
                              _StepUpResultPanel(outcome),
                            ],
                            if (error case final text?) ...[
                              const SizedBox(height: 16),
                              Semantics(
                                liveRegion: true,
                                child: Text(
                                  text,
                                  style: const TextStyle(
                                    color: Color(0xffa73539),
                                  ),
                                ),
                              ),
                            ],
                          ],
                        ),
                    ],
                  ),
                ),
                const SizedBox(height: 12),
                if (closed)
                  FilledButton(
                    onPressed: () =>
                        Navigator.popUntil(context, (route) => route.isFirst),
                    child: const Text('Retour à l’accueil'),
                  )
                else ...[
                  Material(
                    color: const Color(0xffeaf4f9),
                    borderRadius: BorderRadius.circular(22),
                    child: InkWell(
                      borderRadius: BorderRadius.circular(22),
                      onTap: busy
                          ? null
                          : verificationId != null
                          ? complete
                          : verifyFace,
                      child: Container(
                        width: double.infinity,
                        padding: const EdgeInsets.symmetric(
                          vertical: 22,
                          horizontal: 20,
                        ),
                        child: Column(
                          children: [
                            FingerprintSweep(
                              active: busy,
                              color: teal,
                              child: CircleAvatar(
                                radius: 31,
                                backgroundColor: Colors.white,
                                child: assetIcon(
                                  'portrait',
                                  color: busy ? navy : teal,
                                  size: 35,
                                ),
                              ),
                            ),
                            const SizedBox(height: 13),
                            Text(
                              action,
                              textAlign: TextAlign.center,
                              style: const TextStyle(
                                fontSize: 14,
                                fontWeight: FontWeight.w700,
                                color: navy,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                  TextButton(
                    onPressed: busy ? null : () => Navigator.pop(context),
                    child: Text(
                      merchant ? 'Annuler le paiement' : 'Annuler le virement',
                    ),
                  ),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _InfoLine extends StatelessWidget {
  const _InfoLine(this.icon, this.text);
  final IconData icon;
  final String text;
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 7),
    child: Row(
      children: [
        Icon(icon, size: 18, color: navy),
        const SizedBox(width: 10),
        Expanded(
          child: Text(text, style: const TextStyle(fontSize: 13.5, color: ink)),
        ),
      ],
    ),
  );
}

/// One server check: ✓ for PASS, ✗ for FAIL, otherwise "Indisponible".
class _CheckLine extends StatelessWidget {
  const _CheckLine(this.label, this.check, {this.detail});
  final String label;
  final CheckStatus? check;
  final String? detail;

  @override
  Widget build(BuildContext context) {
    const red = Color(0xffa73539);
    final (icon, color, verdict) = switch (check) {
      CheckStatus(passed: true) => (Icons.check_circle, green, 'Réussi'),
      CheckStatus(failed: true) => (Icons.cancel, red, 'Échec'),
      CheckStatus(status: 'WARNING') => (
        Icons.remove_circle_outline,
        muted,
        'Non concluant',
      ),
      _ => (Icons.remove_circle_outline, muted, 'Indisponible'),
    };
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        children: [
          Icon(icon, size: 19, color: color),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  label,
                  style: const TextStyle(
                    fontSize: 13.5,
                    fontWeight: FontWeight.w600,
                    color: ink,
                  ),
                ),
                if (detail case final text?)
                  Text(
                    text,
                    style: const TextStyle(fontSize: 12, color: muted),
                  ),
              ],
            ),
          ),
          const SizedBox(width: 8),
          Text(
            verdict,
            style: TextStyle(
              fontSize: 12.5,
              fontWeight: FontWeight.w700,
              color: color,
            ),
          ),
        ],
      ),
    );
  }
}

String? _livenessMethod(CheckStatus? liveness) =>
    liveness?.method == 'ACTIVE_CHALLENGE'
    ? 'Défi de mouvements de tête'
    : null;

class _StepUpResultPanel extends StatelessWidget {
  const _StepUpResultPanel(this.result);
  final PaymentStepUpResult result;

  @override
  Widget build(BuildContext context) {
    final approved = result.status == StepUpStatus.approved;
    return Semantics(
      liveRegion: true,
      child: panel(
        Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                roundIcon(
                  approved
                      ? Icons.verified_user_outlined
                      : Icons.gpp_bad_outlined,
                  color: approved ? green : const Color(0xffa73539),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: heading(switch (result.status) {
                    StepUpStatus.approved => 'Vérification faciale acceptée',
                    StepUpStatus.rejected => 'Vérification faciale refusée',
                    StepUpStatus.retry => 'Vidéo inexploitable',
                  }, size: 17),
                ),
              ],
            ),
            const SizedBox(height: 8),
            _CheckLine(
              'Vivacité',
              result.liveness,
              detail: _livenessMethod(result.liveness),
            ),
            _CheckLine('Correspondance du visage', result.identityMatch),
            _CheckLine('Anti-fraude', result.antiSpoofing),
            if (!approved) ...[
              const SizedBox(height: 8),
              caption(
                result.status == StepUpStatus.rejected
                    ? '${_biometricReason(result.reason)} Aucun montant n’a été débité.'
                    : 'La vidéo n’a pas pu être analysée (durée, lumière ou cadrage). Aucun montant n’a été débité.',
              ),
            ],
          ],
        ),
      ),
    );
  }
}

/// What protected a completed operation (payer's receipt).
class _SecuritySection extends StatelessWidget {
  const _SecuritySection(this.security);
  final SecuritySummary security;

  @override
  Widget build(BuildContext context) {
    final verifiedAt = security.verifiedAt?.toLocal();
    return panel(
      Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              roundIcon(Icons.verified_user_outlined, color: green),
              const SizedBox(width: 12),
              Expanded(child: heading('Sécurité de l’opération', size: 17)),
            ],
          ),
          const SizedBox(height: 8),
          if (security.factors.contains(TransactionFactors.session))
            const _CheckLine(
              'Session',
              CheckStatus('PASS'),
              detail: 'Session bancaire authentifiée',
            ),
          _CheckLine(
            'Vérification faciale',
            security.liveness,
            detail: switch (_livenessMethod(security.liveness)) {
              final method? => 'Vivacité · ${method.toLowerCase()}',
              null => 'Vivacité',
            },
          ),
          _CheckLine('Correspondance du visage', security.faceMatch),
          _CheckLine('Anti-fraude', security.antiSpoofing),
          if (security.factors.contains(TransactionFactors.otp))
            _CheckLine(
              'Code OTP',
              CheckStatus(security.otpVerified ? 'PASS' : 'FAIL'),
              detail: 'Code de confirmation à 6 chiffres',
            ),
          const Divider(height: 18),
          detailRow('ID de vérification', security.verificationId),
          if (verifiedAt != null)
            detailRow(
              'Vérifiée le',
              '${formatDate(verifiedAt)} · ${_clock(verifiedAt)}',
            ),
        ],
      ),
    );
  }
}

/// A financial value hidden until the device unlock (Face ID / PIN) passes.
class _PrivateDetailRow extends StatefulWidget {
  const _PrivateDetailRow(this.label, this.value);
  final String label, value;
  @override
  State<_PrivateDetailRow> createState() => _PrivateDetailRowState();
}

class _PrivateDetailRowState extends State<_PrivateDetailRow>
    with PrivateVisibility<_PrivateDetailRow> {
  @override
  Widget build(BuildContext context) => Row(
    children: [
      Expanded(
        child: detailRow(
          widget.label,
          privateValuesVisible ? widget.value : '••••••••',
        ),
      ),
      IconButton(
        onPressed: togglePrivateValues,
        tooltip: privateValuesVisible
            ? 'Masquer le solde après opération'
            : 'Afficher le solde après opération',
        icon: Icon(
          privateValuesVisible
              ? Icons.visibility_off_outlined
              : Icons.visibility_outlined,
          size: 16,
        ),
      ),
    ],
  );
}

class _OtpDialog extends StatefulWidget {
  const _OtpDialog({
    required this.initial,
    required this.resend,
    required this.confirm,
  });
  final OtpChallenge initial;
  final Future<OtpChallenge> Function() resend;
  final Future<TransactionReceipt> Function(String code) confirm;
  @override
  State<_OtpDialog> createState() => _OtpDialogState();
}

class _OtpDialogState extends State<_OtpDialog> {
  late OtpChallenge otp = widget.initial;
  late int attempts = otp.attemptsRemaining;
  final code = TextEditingController();
  bool working = false;
  String? error;

  @override
  void dispose() {
    code.dispose();
    super.dispose();
  }

  Future<void> submit() async {
    if (working || code.text.length != 6) return;
    setState(() {
      working = true;
      error = null;
    });
    try {
      final receipt = await widget.confirm(code.text);
      if (mounted) Navigator.pop(context, receipt);
    } on ApiException catch (e) {
      if (!mounted) return;
      switch (e.code) {
        case 'OTP_INVALID':
          setState(() {
            attempts = attempts > 0 ? attempts - 1 : 0;
            working = false;
            code.clear();
            error = 'Code incorrect. Il vous reste $attempts essai(s).';
          });
        case 'OTP_EXPIRED' || 'OTP_REQUIRED':
          setState(() {
            working = false;
            code.clear();
            error = _transactionMessage(e);
          });
        default:
          Navigator.pop(context, e);
      }
    }
  }

  Future<void> resend() async {
    if (working) return;
    setState(() {
      working = true;
      error = null;
    });
    try {
      final next = await widget.resend();
      if (!mounted) return;
      setState(() {
        otp = next;
        attempts = next.attemptsRemaining;
        working = false;
        code.clear();
      });
    } on ApiException catch (e) {
      if (!mounted) return;
      if (_closesIntent(e.code)) {
        Navigator.pop(context, e);
      } else {
        setState(() {
          working = false;
          error = _transactionMessage(e);
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    scrollable: true,
    icon: const Center(child: BeaLogo(size: 36)),
    title: const Text('Code de confirmation'),
    content: Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        caption(
          'Montant élevé : la banque demande un code à 6 chiffres en plus de la vérification faciale.',
        ),
        if (otp.simulated && otp.devCode != null) ...[
          const SizedBox(height: 10),
          Semantics(
            liveRegion: true,
            child: Container(
              width: double.infinity,
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: const Color(0xfffff6e0),
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: const Color(0xffe8c879)),
              ),
              child: Text(
                'Code de démonstration (aucun SMS envoyé) : ${otp.devCode}',
                style: const TextStyle(
                  color: Color(0xff6b4a00),
                  fontSize: 13,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
          ),
        ],
        const SizedBox(height: 14),
        TextField(
          controller: code,
          autofocus: true,
          enabled: !working,
          keyboardType: TextInputType.number,
          maxLength: 6,
          textAlign: TextAlign.center,
          inputFormatters: [FilteringTextInputFormatter.digitsOnly],
          style: const TextStyle(
            fontSize: 22,
            letterSpacing: 8,
            fontWeight: FontWeight.w700,
            color: ink,
          ),
          decoration: const InputDecoration(
            labelText: 'Code à 6 chiffres',
            counterText: '',
          ),
          onChanged: (_) => setState(() {}),
          onSubmitted: (_) => submit(),
        ),
        const SizedBox(height: 8),
        caption(
          '$attempts essai(s) restant(s) · expire à ${_clock(otp.expiresAt)}',
        ),
        if (error case final text?)
          Semantics(
            liveRegion: true,
            child: Text(
              text,
              textAlign: TextAlign.center,
              style: const TextStyle(color: Color(0xffa73539)),
            ),
          ),
        if (working) const LinearProgressIndicator(color: teal),
      ],
    ),
    actions: [
      Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          FilledButton(
            style: FilledButton.styleFrom(minimumSize: const Size(0, 48)),
            onPressed: working || code.text.length != 6 ? null : submit,
            child: const Text('Valider'),
          ),
          TextButton(
            onPressed: working ? null : resend,
            child: const Text('Renvoyer un code'),
          ),
          TextButton(
            onPressed: working ? null : () => Navigator.pop(context),
            child: const Text('Annuler'),
          ),
        ],
      ),
    ],
  );
}

/// "Mon code QR" in connected mode: a short-lived code signed by the bank.
class _ReceiveQrSheet extends StatefulWidget {
  const _ReceiveQrSheet({required this.live});
  final _Live live;
  @override
  State<_ReceiveQrSheet> createState() => _ReceiveQrSheetState();
}

class _ReceiveQrSheetState extends State<_ReceiveQrSheet> {
  ReceiveQr? qr;
  String? error, amount;
  bool loading = true;
  DateTime now = DateTime.now();
  Timer? ticker;

  @override
  void initState() {
    super.initState();
    fetch();
    ticker = Timer.periodic(const Duration(seconds: 1), (_) {
      if (mounted) setState(() => now = DateTime.now());
    });
  }

  @override
  void dispose() {
    ticker?.cancel();
    super.dispose();
  }

  Future<void> load() async {
    setState(() {
      loading = true;
      error = null;
    });
    await fetch();
  }

  Future<void> fetch() async {
    try {
      final next = await widget.live.bank.receiveQr(amount: amount);
      if (!mounted) return;
      setState(() {
        qr = next;
        loading = false;
        now = DateTime.now();
      });
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        loading = false;
        error = _transactionMessage(e);
      });
    }
  }

  Future<void> requestAmount() async {
    if (amount != null) {
      amount = null;
      await load();
      return;
    }
    final value = await showDialog<String>(
      context: context,
      builder: (_) => _InputDialog(
        title: 'Demander un montant',
        label: 'Montant (DZD)',
        hint: 'Ex. : 1500',
        keyboard: TextInputType.number,
        formatters: [FilteringTextInputFormatter.digitsOnly],
        maxLength: 7,
        valid: (v) => (int.tryParse(v) ?? 0) > 0,
        action: 'Générer le QR',
      ),
    );
    if (!mounted || value == null) return;
    amount = '${int.parse(value)}.00';
    await load();
  }

  @override
  Widget build(BuildContext context) {
    final code = qr;
    final left = code?.expiresAt?.difference(now);
    final expired = left != null && left.isNegative;
    return SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(24, 0, 24, 24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const BeaLogo(size: 36),
            heading('Mon code QR'),
            const SizedBox(height: 16),
            if (code == null)
              SizedBox.square(
                dimension: 195,
                child: Center(
                  child: loading
                      ? const CircularProgressIndicator(color: teal)
                      : Text(
                          error ?? 'Code indisponible.',
                          textAlign: TextAlign.center,
                          style: const TextStyle(color: Color(0xffa73539)),
                        ),
                ),
              )
            else ...[
              Opacity(
                opacity: expired || loading ? .25 : 1,
                child: IconArrival(
                  child: QrImageView(data: code.payload, size: 195),
                ),
              ),
              const SizedBox(height: 8),
              Text(
                code.displayName,
                style: const TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w800,
                  color: ink,
                ),
              ),
              if (code.phoneMasked != null) caption(code.phoneMasked!),
              if (code.amount != null)
                Text(
                  'Montant demandé : ${formatDecimalAmount(code.amount!)} ${code.currency}',
                  style: const TextStyle(
                    color: navy,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              const SizedBox(height: 6),
              if (left != null)
                Semantics(
                  liveRegion: expired,
                  child: Text(
                    expired
                        ? 'Code expiré : actualisez-le.'
                        : 'Expire dans ${left.inMinutes}:${(left.inSeconds % 60).toString().padLeft(2, '0')}',
                    style: TextStyle(
                      color: expired ? const Color(0xffa73539) : muted,
                      fontSize: 13,
                    ),
                  ),
                ),
              if (error != null)
                Text(
                  error!,
                  textAlign: TextAlign.center,
                  style: const TextStyle(color: Color(0xffa73539)),
                ),
            ],
            const SizedBox(height: 14),
            Row(
              children: [
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: loading ? null : load,
                    icon: const Icon(Icons.refresh, size: 18),
                    label: const Text('Actualiser'),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: OutlinedButton(
                    onPressed: loading ? null : requestAmount,
                    child: Text(
                      amount == null ? 'Demander un montant' : 'Montant libre',
                      textAlign: TextAlign.center,
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 10),
            caption(
              'Code signé par la banque. Le payeur voit votre nom masqué et confirme par vérification faciale.',
            ),
          ],
        ),
      ),
    );
  }
}

/// Single-field dialog in the design's "Nouveau bénéficiaire" style.
class _InputDialog extends StatefulWidget {
  const _InputDialog({
    required this.title,
    required this.label,
    required this.action,
    required this.valid,
    this.hint,
    this.help,
    this.initial = '',
    this.keyboard,
    this.formatters,
    this.maxLength,
    this.prefix,
    this.normalize,
  });
  final String title, label, action;
  final String? hint, help;
  final String initial;
  final TextInputType? keyboard;
  final List<TextInputFormatter>? formatters;
  final int? maxLength;
  final Widget? prefix;
  final bool Function(String value) valid;
  final String Function(String value)? normalize;
  @override
  State<_InputDialog> createState() => _InputDialogState();
}

class _InputDialogState extends State<_InputDialog> {
  late final field = TextEditingController(text: widget.initial);

  @override
  void dispose() {
    field.dispose();
    super.dispose();
  }

  String get value => field.text.trim();

  void accept() {
    if (!widget.valid(value)) return;
    Navigator.pop(context, widget.normalize?.call(value) ?? value);
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    scrollable: true,
    icon: const Center(child: BeaLogo(size: 36)),
    title: Text(widget.title),
    content: Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        TextField(
          controller: field,
          autofocus: true,
          keyboardType: widget.keyboard,
          inputFormatters: widget.formatters,
          maxLength: widget.maxLength,
          decoration: InputDecoration(
            labelText: widget.label,
            hintText: widget.hint,
            prefixIcon: widget.prefix,
            prefixIconConstraints: const BoxConstraints(minHeight: 40),
          ),
          onChanged: (_) => setState(() {}),
          onSubmitted: (_) => accept(),
        ),
        if (widget.help case final help?) ...[
          const SizedBox(height: 8),
          caption(help),
        ],
      ],
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Annuler'),
      ),
      TextButton(
        onPressed: widget.valid(value) ? accept : null,
        child: Text(widget.action),
      ),
    ],
  );
}

/// Connected transfers: the beneficiary is a mobile number; the bank returns
/// the (masked) name on the review screen.
class _PhoneRecipientDialog extends StatelessWidget {
  const _PhoneRecipientDialog();
  @override
  Widget build(BuildContext context) => _InputDialog(
    title: 'Nouveau bénéficiaire',
    label: 'Numéro de mobile',
    hint: '661 23 45 45',
    help:
        'Le nom du bénéficiaire vous sera présenté par la banque avant la confirmation.',
    keyboard: TextInputType.phone,
    formatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9 ]'))],
    maxLength: 12,
    prefix: algeriaPhonePrefix(),
    valid: isAlgerianMobile,
    normalize: (v) => v.replaceAll(' ', ''),
    action: 'Continuer',
  );
}

class _NoteDialog extends StatelessWidget {
  const _NoteDialog({this.initial = ''});
  final String initial;
  @override
  Widget build(BuildContext context) => _InputDialog(
    title: 'Motif',
    label: 'Motif (facultatif)',
    hint: 'Ex. : Loyer',
    initial: initial,
    maxLength: 140,
    valid: (_) => true,
    action: 'Valider',
  );
}

/// `+213` field prefix with the Algerian flag, styled like the account-opening
/// mobile field (used by the connected transfer recipient entry).
Widget algeriaPhonePrefix() => Padding(
  padding: const EdgeInsets.symmetric(horizontal: 12),
  child: Row(
    mainAxisSize: MainAxisSize.min,
    children: [
      Semantics(
        label: 'Algérie',
        image: true,
        child: ClipRRect(
          borderRadius: BorderRadius.circular(3),
          child: SvgPicture.asset(
            'assets/icons/algeria.svg',
            width: 24,
            height: 16,
            excludeFromSemantics: true,
          ),
        ),
      ),
      const SizedBox(width: 7),
      const Text(
        '+213',
        style: TextStyle(color: ink, fontWeight: FontWeight.w600),
      ),
      const SizedBox(width: 10),
      const SizedBox(
        height: 20,
        child: VerticalDivider(width: 1, color: Color(0xffd3dfe9)),
      ),
    ],
  ),
);

/// National mobile number after `+213` (5, 6 or 7 then 8 digits), the same
/// rule as account opening; spaces are ignored.
bool isAlgerianMobile(String value) =>
    RegExp(r'^[567][0-9]{8}$').hasMatch(value.replaceAll(' ', ''));
