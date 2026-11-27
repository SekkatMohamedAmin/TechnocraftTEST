// Match the Material API used by the stable Flutter target.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';

import '../../app/theme.dart';
import '../../core/network/api_client.dart';
import '../../core/network/api_exception.dart';
import 'payment_authorize_request.dart';

class PaymentScreen extends StatefulWidget {
  const PaymentScreen({
    super.key,
    required this.api,
    required this.verificationSessionId,
  });

  final ApiClient api;
  final String? verificationSessionId;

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
  Map<String, dynamic>? _result;

  @override
  void initState() {
    super.initState();
    _session.text = widget.verificationSessionId ?? '';
  }

  @override
  void didUpdateWidget(covariant PaymentScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.verificationSessionId != widget.verificationSessionId) {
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
    if (!_formKey.currentState!.validate()) return;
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
      if (mounted) setState(() => _result = response);
    } on ApiException catch (error) {
      if (mounted) {
        setState(() {
          _error = error.message;
          _blocked = error.code == 'BIOMETRIC_VERIFICATION_INSUFFICIENT';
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
        Container(
          height: 136,
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(24),
            gradient: const LinearGradient(
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
              colors: [Color(0xFF0A5596), BeaColors.navy, BeaColors.deepNavy],
            ),
          ),
          child: const Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(Icons.qr_code_2, color: Color(0xFF73D9F0), size: 54),
              SizedBox(width: 15),
              Flexible(
                child: Text(
                  'Paiement marchand\navec autorisation sécurisée',
                  style: TextStyle(
                    color: Colors.white,
                    fontWeight: FontWeight.w700,
                    height: 1.35,
                  ),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 20),
        const _PaymentInfo(
          text:
              'Saisissez la référence du marchand et le montant du paiement de démonstration.',
        ),
        const SizedBox(height: 18),
        Form(
          key: _formKey,
          child: Column(
            children: [
              TextFormField(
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
                onPressed: _loading ? null : _authorize,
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
                      : 'Demander l’autorisation',
                ),
              ),
            ],
          ),
        ),
        if (_error != null) ...[
          const SizedBox(height: 15),
          _PaymentOutcome(
            title: _blocked ? 'Paiement bloqué' : 'Autorisation indisponible',
            message: _error!,
            icon: Icons.block_outlined,
            color: BeaColors.alert,
          ),
        ],
        if (_result != null) ...[
          const SizedBox(height: 15),
          _PaymentOutcome(
            title: authorized ? 'Paiement autorisé' : 'Paiement bloqué',
            message:
                _result?['reason']?.toString() ?? 'Réponse reçue du backend.',
            icon: authorized
                ? Icons.check_circle_outline
                : Icons.block_outlined,
            color: authorized ? BeaColors.ok : BeaColors.alert,
            paymentId: _result?['payment_id']?.toString(),
          ),
        ],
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
  Widget build(BuildContext context) => Align(
    alignment: Alignment.centerLeft,
    child: Image.asset('assets/bea-lockup.png', height: 32),
  );
}

class _PaymentInfo extends StatelessWidget {
  const _PaymentInfo({required this.text});

  final String text;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(14),
    decoration: BoxDecoration(
      color: BeaColors.mist,
      borderRadius: BorderRadius.circular(16),
    ),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Icon(Icons.info_outline, color: BeaColors.sea, size: 20),
        const SizedBox(width: 10),
        Expanded(
          child: Text(
            text,
            style: const TextStyle(
              color: BeaColors.navy,
              fontSize: 12,
              height: 1.4,
            ),
          ),
        ),
      ],
    ),
  );
}

class _PaymentOutcome extends StatelessWidget {
  const _PaymentOutcome({
    required this.title,
    required this.message,
    required this.icon,
    required this.color,
    this.paymentId,
  });

  final String title;
  final String message;
  final IconData icon;
  final Color color;
  final String? paymentId;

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
        Icon(icon, color: color),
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
