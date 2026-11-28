// Match the Material API used by the stable Flutter target.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../app/bea_logo.dart';
import '../../app/theme.dart';
import '../../app/motion.dart';
import '../../core/bank/bank_backend.dart';
import '../../core/network/api_client.dart';
import '../../core/network/api_exception.dart';
import '../liveness/challenge_recorder.dart';
import 'dev_session.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({
    super.key,
    required this.api,
    required this.onLogin,
    required this.onBack,
  });

  final ApiClient api;
  final Future<void> Function(String token, String userId) onLogin;
  final VoidCallback onBack;

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _formKey = GlobalKey<FormState>();
  final _identifier = TextEditingController();
  bool _loading = false;
  String? _error;

  @override
  void dispose() {
    _identifier.dispose();
    super.dispose();
  }

  Future<void> _login() async {
    if (_loading || !_formKey.currentState!.validate()) return;
    FocusManager.instance.primaryFocus?.unfocus();
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final challengeJson = await widget.api.post(
        '/api/v1/auth/login/challenge',
        body: {'identifier': _identifier.text.trim()},
      );
      final challenge = _parseChallenge(challengeJson);
      if (!mounted) return;
      final video = await ChallengeRecorder.record(
        context,
        challenge,
        title: 'Connexion sécurisée',
      );
      if (video == null || !mounted) return;
      if (challenge.maxVideoBytes case final max?
          when video.bytes.length > max) {
        throw const ApiException(
          statusCode: 413,
          code: 'VIDEO_TOO_LARGE',
          message: 'La vidéo est trop volumineuse. Recommencez.',
        );
      }
      await widget.api.putBytes(
        '/api/v1/auth/login/${Uri.encodeComponent(challenge.id)}/video',
        bytes: video.bytes,
        contentType: video.contentType,
      );
      final result = await widget.api.post(
        '/api/v1/auth/login/verify',
        body: {'login_verification_id': challenge.id},
      );
      final userId = result['user_id'];
      if (userId is! String || userId.isEmpty) throw invalidResponse;
      final session = DevSession.fromJson(result, userId);
      if (!mounted) return;
      await widget.onLogin(session.token, session.userId);
    } on ApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } catch (_) {
      if (mounted) setState(() => _error = 'Connexion impossible. Réessayez.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  LivenessChallenge _parseChallenge(Map<String, dynamic> json) {
    final id = json['login_verification_id'];
    final rawSteps = json['steps'];
    final expiresAt = DateTime.tryParse('${json['expires_at'] ?? ''}');
    if (id is! String ||
        id.isEmpty ||
        rawSteps is! List ||
        rawSteps.isEmpty ||
        expiresAt == null) {
      throw invalidResponse;
    }
    return LivenessChallenge(
      id: id,
      steps: [for (final step in rawSteps) ChallengeStep.parse(step)],
      expiresAt: expiresAt,
      maxVideoBytes: json['max_video_bytes'] is num
          ? (json['max_video_bytes'] as num).toInt()
          : null,
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: DecoratedBox(
        decoration: const BoxDecoration(
          gradient: LinearGradient(
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
            colors: [Color(0xFFF6FAFE), Colors.white, Color(0xFFEAF3FB)],
          ),
        ),
        child: SafeArea(
          child: Form(
            key: _formKey,
            child: ListView(
              padding: const EdgeInsets.fromLTRB(24, 22, 24, 28),
              children: [
                Row(
                  children: [
                    IconButton(
                      tooltip: 'Retour',
                      onPressed: _loading ? null : widget.onBack,
                      icon: const Icon(Icons.arrow_back, color: BeaColors.navy),
                    ),
                    const Expanded(
                      child: Align(
                        alignment: Alignment.centerLeft,
                        child: BeaLogo(size: 48),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 44),
                Container(
                  height: 190,
                  decoration: BoxDecoration(
                    borderRadius: BorderRadius.circular(28),
                    gradient: const LinearGradient(
                      begin: Alignment.topLeft,
                      end: Alignment.bottomRight,
                      colors: [
                        Color(0xFF0A5A9D),
                        BeaColors.navy,
                        BeaColors.deepNavy,
                      ],
                    ),
                  ),
                  child: Stack(
                    children: [
                      const Positioned(
                        right: 22,
                        top: 20,
                        child: Opacity(opacity: .5, child: BeaLogo(size: 112)),
                      ),
                      const Positioned(
                        left: 22,
                        top: 22,
                        child: Icon(
                          Icons.verified_user_outlined,
                          color: Color(0xFF73D9F0),
                          size: 28,
                        ),
                      ),
                      Positioned(
                        left: 22,
                        right: 22,
                        bottom: 22,
                        child: Text(
                          'Votre banque,\nplus proche de vous',
                          style: Theme.of(context).textTheme.headlineSmall
                              ?.copyWith(
                                color: Colors.white,
                                fontWeight: FontWeight.w800,
                                height: 1.12,
                              ),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 26),
                Text(
                  'Bienvenue',
                  style: Theme.of(context).textTheme.headlineMedium?.copyWith(
                    color: BeaColors.navy,
                    fontWeight: FontWeight.w800,
                  ),
                ),
                const SizedBox(height: 7),
                const Text(
                  'Saisissez votre identifiant pour vérifier votre identité avec un défi biométrique.',
                  style: TextStyle(color: BeaColors.muted, height: 1.45),
                ),
                const SizedBox(height: 24),
                TextFormField(
                  controller: _identifier,
                  enabled: !_loading,
                  textCapitalization: TextCapitalization.none,
                  textInputAction: TextInputAction.done,
                  autofillHints: const [AutofillHints.username],
                  inputFormatters: [
                    FilteringTextInputFormatter.allow(RegExp(r'[a-zA-Z0-9]')),
                  ],
                  onFieldSubmitted: (_) => _login(),
                  decoration: const InputDecoration(
                    labelText: 'Identifiant client',
                    hintText: 'Lettres et chiffres',
                    prefixIcon: Icon(Icons.person_outline),
                  ),
                  validator: (value) {
                    final identifier = value?.trim() ?? '';
                    if (identifier.isEmpty) {
                      return 'Saisissez votre identifiant.';
                    }
                    if (identifier.length < 2 || identifier.length > 255) {
                      return 'L’identifiant doit contenir entre 2 et 255 caractères.';
                    }
                    if (!RegExp(r'^[a-zA-Z0-9]+$').hasMatch(identifier)) {
                      return 'Utilisez uniquement des lettres et des chiffres.';
                    }
                    return null;
                  },
                ),
                const SizedBox(height: 12),
                if (_error != null)
                  Reveal(child: _ErrorBanner(message: _error!)),
                ElevatedButton.icon(
                  onPressed: _loading ? null : _login,
                  icon: _loading
                      ? const SizedBox.square(
                          dimension: 22,
                          child: CircularProgressIndicator(
                            strokeWidth: 2,
                            color: Colors.white,
                          ),
                        )
                      : const Icon(Icons.face_retouching_natural_outlined),
                  label: Text(
                    _loading ? 'Vérification…' : 'Continuer avec mon visage',
                  ),
                ),
                const SizedBox(height: 16),
                const _BiometricNote(),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _BiometricNote extends StatelessWidget {
  const _BiometricNote();

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(14),
    decoration: BoxDecoration(
      color: BeaColors.mist,
      borderRadius: BorderRadius.circular(16),
    ),
    child: const Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(Icons.info_outline, color: BeaColors.sea, size: 19),
        SizedBox(width: 10),
        Expanded(
          child: Text(
            'Une courte vidéo guidée vérifie votre identité auprès du serveur sécurisé.',
            style: TextStyle(color: BeaColors.navy, height: 1.4, fontSize: 12),
          ),
        ),
      ],
    ),
  );
}

class _ErrorBanner extends StatelessWidget {
  const _ErrorBanner({required this.message});

  final String message;

  @override
  Widget build(BuildContext context) => Container(
    margin: const EdgeInsets.only(bottom: 12),
    padding: const EdgeInsets.all(14),
    decoration: BoxDecoration(
      color: const Color(0xFFFFEEEE),
      borderRadius: BorderRadius.circular(14),
    ),
    child: Row(
      children: [
        const Icon(Icons.error_outline, color: BeaColors.alert),
        const SizedBox(width: 9),
        Expanded(
          child: Text(
            message,
            style: const TextStyle(color: BeaColors.alert, fontSize: 13),
          ),
        ),
      ],
    ),
  );
}
