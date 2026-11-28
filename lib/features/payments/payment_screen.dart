// Match the Material API used by the stable Flutter target.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_animate/flutter_animate.dart';

import '../../app/bea_logo.dart';
import '../../app/theme.dart';
import '../../app/motion.dart';
import '../../core/network/api_client.dart';
import '../../core/network/api_exception.dart';
import 'payment_authorize_request.dart';

class PaymentScreen extends StatefulWidget {
  const PaymentScreen({
    super.key,
    required this.api,
    required this.verificationSessionId,
    this.onAuthorized,
    this.onVerify,
  });

  final ApiClient api;
  final String? verificationSessionId;
  final VoidCallback? onAuthorized;
  final VoidCallback? onVerify;

  @override
  State<PaymentScreen> createState() => _PaymentScreenState();
}

class _PaymentScreenState extends State<PaymentScreen> {
  final _formKey = GlobalKey<FormState>();
  final _amount = TextEditingController();
  final _recipient = TextEditingController();
  final _session = TextEditingController();
  bool _loading = false;
  String? _error;
  bool _blocked = false;
  bool _needsVerification = false;
  bool _uncertain = false;
  bool get _finished => _result?['status'] == 'AUTHORIZED' || _uncertain;
  Map<String, dynamic>? _result;

  @override
  void initState() {
    super.initState();
    _session.text = widget.verificationSessionId ?? '';
  }

  @override
  void didUpdateWidget(covariant PaymentScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (!_loading &&
        !_finished &&
        oldWidget.verificationSessionId != widget.verificationSessionId) {
      _session.text = widget.verificationSessionId ?? '';
    }
  }

  @override
  void dispose() {
    _amount.dispose();
    _recipient.dispose();
    _session.dispose();
    super.dispose();
  }

  Future<void> _authorize() async {
    if (_loading || _finished || !_formKey.currentState!.validate()) return;
    FocusManager.instance.primaryFocus?.unfocus();
    setState(() {
      _loading = true;
      _error = null;
      _result = null;
    });
    try {
      final response = await widget.api.post(
        '/api/v1/payments/authorize',
        body: PaymentAuthorizeRequest(
          amount: _amount.text.trim().replaceAll(',', '.'),
          currency: 'DZD',
          recipientReference: _recipient.text.trim(),
          verificationSessionId: _session.text.trim(),
        ).toJson(),
      );
      if (!mounted) return;
      if (!const {'AUTHORIZED', 'REJECTED'}.contains(response['status']) ||
          response['payment_id'] is! String ||
          (response['payment_id'] as String).isEmpty ||
          response['amount'] is! String ||
          response['currency'] is! String ||
          response['recipient_reference'] is! String) {
        throw const ApiException(
          statusCode: 0,
          code: 'INVALID_RESPONSE',
          message: 'Réponse de paiement incomplète.',
        );
      }
      setState(() => _result = response);
      if (response['status'] == 'AUTHORIZED') {
        HapticFeedback.lightImpact();
        widget.onAuthorized?.call();
      }
    } on ApiException catch (error) {
      if (mounted) {
        setState(() {
          _needsVerification = const {
            'BIOMETRIC_VERIFICATION_INSUFFICIENT',
            'VERIFICATION_EXPIRED_STALE',
            'VERIFICATION_SESSION_EXPIRED',
            'VERIFICATION_SESSION_NOT_FOUND',
          }.contains(error.code);
          _blocked =
              _needsVerification ||
              error.code == 'INSUFFICIENT_BALANCE' ||
              error.code == 'WALLET_INACTIVE' ||
              error.statusCode == 403;
          _uncertain =
              const {
                'NETWORK',
                'TIMEOUT',
                'INVALID_RESPONSE',
              }.contains(error.code) ||
              error.statusCode >= 500;
          _error = _uncertain
              ? 'La confirmation du serveur n’est pas disponible. Vérifiez votre opération avant de lancer un nouveau paiement.'
              : error.message;
        });
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final authorized = _result?['status'] == 'AUTHORIZED';
    return ListView(
      padding: const EdgeInsets.fromLTRB(22, 18, 22, 30),
      children: [
        const _PaymentBrand(),
        const SizedBox(height: 25),
        Text(
          'Paiement sécurisé',
          style: Theme.of(context).textTheme.headlineSmall?.copyWith(
            color: BeaColors.navy,
            fontWeight: FontWeight.w800,
          ),
        ),
        const SizedBox(height: 7),
        const Text(
          'Vérifiez le montant et le bénéficiaire avant de continuer.',
          style: TextStyle(color: BeaColors.muted, height: 1.4),
        ),
        const SizedBox(height: 20),
        AnimatedBuilder(
          animation: Listenable.merge([_amount, _recipient]),
          builder: (context, _) {
            final amount = _amount.text.trim().replaceAll('.', ',');
            final recipient = _recipient.text.trim();
            return Container(
              padding: const EdgeInsets.all(20),
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(24),
                gradient: const LinearGradient(
                  begin: Alignment.topLeft,
                  end: Alignment.bottomRight,
                  colors: [Color(0xff0a5596), BeaColors.deepNavy],
                ),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Montant du paiement',
                    style: TextStyle(color: Colors.white70, fontSize: 13),
                  ),
                  const SizedBox(height: 6),
                  FittedBox(
                    fit: BoxFit.scaleDown,
                    alignment: Alignment.centerLeft,
                    child: Text(
                      '${amount.isEmpty ? '—' : amount} DZD',
                      style: const TextStyle(
                        color: Colors.white,
                        fontSize: 32,
                        fontWeight: FontWeight.w800,
                        letterSpacing: -1,
                      ),
                    ),
                  ),
                  const SizedBox(height: 14),
                  const Divider(color: Colors.white24, height: 1),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      const Icon(
                        Icons.storefront_outlined,
                        color: Color(0xffaee8f6),
                        size: 18,
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Text(
                          recipient.isEmpty
                              ? 'Référence marchand à renseigner'
                              : recipient,
                          style: const TextStyle(
                            color: Colors.white,
                            fontWeight: FontWeight.w600,
                          ),
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            );
          },
        ),
        const SizedBox(height: 20),
        Form(
          key: _formKey,
          child: Column(
            children: [
              TextFormField(
                readOnly: _loading || _finished,
                controller: _amount,
                keyboardType: const TextInputType.numberWithOptions(
                  decimal: true,
                ),
                decoration: const InputDecoration(
                  labelText: 'Montant (DZD)',
                  prefixIcon: Icon(Icons.payments_outlined),
                ),
                validator: (value) {
                  final amount = double.tryParse(
                    (value ?? '').trim().replaceAll(',', '.'),
                  );
                  if (amount == null || !amount.isFinite || amount <= 0) {
                    return 'Saisissez un montant supérieur à zéro.';
                  }
                  final pieces = value!.trim().replaceAll(',', '.').split('.');
                  final decimals = pieces.length > 1 ? pieces[1] : '';
                  if (decimals.length > 2) {
                    return 'Deux décimales maximum.';
                  }
                  return null;
                },
              ),
              const SizedBox(height: 12),
              TextFormField(
                readOnly: _loading || _finished,
                controller: _recipient,
                maxLength: 128,
                textCapitalization: TextCapitalization.characters,
                decoration: const InputDecoration(
                  labelText: 'Référence marchand',
                  prefixIcon: Icon(Icons.storefront_outlined),
                ),
                validator: (value) => (value?.trim().length ?? 0) < 2
                    ? 'Saisissez une référence marchand.'
                    : null,
              ),
              const SizedBox(height: 12),
              TextFormField(
                readOnly: _loading || _finished,
                controller: _session,
                maxLength: 64,
                decoration: const InputDecoration(
                  labelText: 'Session de vérification',
                  prefixIcon: Icon(Icons.fingerprint),
                ),
                validator: (value) => (value?.trim().isEmpty ?? true)
                    ? 'Une session KYC est requise par le contrat API.'
                    : null,
              ),
              const SizedBox(height: 16),
              ElevatedButton.icon(
                onPressed: _loading || _finished ? null : _authorize,
                icon: _loading
                    ? const SizedBox.square(
                        dimension: 18,
                        child: CircularProgressIndicator(
                          strokeWidth: 2,
                          color: Colors.white,
                        ),
                      )
                    : const Icon(Icons.lock_outline),
                label: Text(
                  _loading
                      ? 'Autorisation en cours…'
                      : _finished
                      ? 'Demande envoyée'
                      : 'Demander l’autorisation',
                ),
              ),
            ],
          ),
        ),
        if (_error != null) ...[
          const SizedBox(height: 15),
          Reveal(
            child:
                Semantics(
                      liveRegion: true,
                      child: _PaymentOutcome(
                        title: _uncertain
                            ? 'Confirmation en attente'
                            : _blocked
                            ? 'Paiement bloqué'
                            : 'Autorisation indisponible',
                        message: _error!,
                        icon: _uncertain
                            ? Icons.schedule
                            : Icons.block_outlined,
                        color: _uncertain ? BeaColors.navy : BeaColors.alert,
                      ),
                    )
                    .animate(key: ValueKey(_error))
                    .shakeX(
                      duration: const Duration(milliseconds: 360),
                      hz: 3,
                      amount: 4,
                    ),
          ),
          if (_needsVerification && widget.onVerify != null)
            TextButton(
              onPressed: widget.onVerify,
              child: const Text('Ouvrir mon dossier d’identité'),
            ),
        ],
        if (_result != null) ...[
          const SizedBox(height: 15),
          Reveal(
            child: Semantics(
              liveRegion: true,
              child: _PaymentOutcome(
                title: authorized ? 'Paiement autorisé' : 'Paiement bloqué',
                message:
                    '${_result?['amount']} ${_result?['currency']} · ${_result?['recipient_reference']}',
                icon: authorized
                    ? Icons.check_circle_outline
                    : Icons.block_outlined,
                color: authorized ? BeaColors.ok : BeaColors.alert,
                approved: authorized,
                paymentId: _result?['payment_id']?.toString(),
              ),
            ),
          ),
        ],
        if (_finished)
          TextButton(
            onPressed: () => setState(() {
              _result = null;
              _error = null;
              _uncertain = false;
              _needsVerification = false;
              _amount.clear();
              _recipient.clear();
              _session.text = widget.verificationSessionId ?? '';
            }),
            child: const Text('Nouveau paiement'),
          ),
        const SizedBox(height: 12),
        const Text(
          'Le backend reste l’unique autorité pour l’authentification biométrique et l’autorisation. Aucun champ d’approbation n’est envoyé depuis l’application.',
          style: TextStyle(color: BeaColors.muted, fontSize: 12, height: 1.45),
        ),
      ],
    );
  }
}

class _PaymentBrand extends StatelessWidget {
  const _PaymentBrand();

  @override
  Widget build(BuildContext context) =>
      Align(alignment: Alignment.centerLeft, child: const BeaLogo(size: 44));
}

class _PaymentOutcome extends StatelessWidget {
  const _PaymentOutcome({
    required this.title,
    required this.message,
    required this.icon,
    required this.color,
    this.paymentId,
    this.approved = false,
  });

  final String title;
  final String message;
  final IconData icon;
  final Color color;
  final String? paymentId;
  final bool approved;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(15),
    decoration: BoxDecoration(
      color: color.withValues(alpha: .08),
      borderRadius: BorderRadius.circular(18),
    ),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (approved)
          ApprovalSeal(size: 28, color: color)
        else
          IconArrival(
            key: ValueKey(icon),
            child: Icon(icon, color: color),
          ),
        const SizedBox(width: 11),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                title,
                style: TextStyle(color: color, fontWeight: FontWeight.w800),
              ),
              const SizedBox(height: 4),
              Text(
                message,
                style: const TextStyle(
                  color: BeaColors.ink,
                  fontSize: 13,
                  height: 1.4,
                ),
              ),
              if (paymentId != null) ...[
                const SizedBox(height: 5),
                Text(
                  'Référence : $paymentId',
                  style: const TextStyle(color: BeaColors.muted, fontSize: 11),
                ),
              ],
            ],
          ),
        ),
      ],
    ),
  );
}
