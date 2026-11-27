// Match the Material API used by the stable Flutter target.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';

import '../../app/theme.dart';
import '../../app/motion.dart';
import 'dev_session.dart';
import '../../core/network/api_client.dart';
import '../../core/network/api_exception.dart';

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
  String _userId = 'user_a';
  bool _loading = false;
  String? _error;

  Future<void> _login() async {
    if (_loading) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final result = await widget.api.post(
        '/api/v1/auth/dev-login',
        body: {'user_id': _userId},
      );
      if (!mounted) return;
      final session = DevSession.fromJson(result, _userId);
      await widget.onLogin(session.token, session.userId);
    } on ApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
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
                  Expanded(child: _brand(context)),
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
                    Positioned(
                      right: 22,
                      top: 20,
                      child: Icon(
                        Icons.account_balance,
                        size: 112,
                        color: Colors.white.withValues(alpha: .09),
                      ),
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
                'Accédez à votre espace de démonstration sécurisé.',
                style: TextStyle(color: BeaColors.muted, height: 1.45),
              ),
              const SizedBox(height: 24),
              DropdownButtonFormField<String>(
                initialValue: _userId,
                decoration: const InputDecoration(
                  labelText: 'Identité de test',
                  prefixIcon: Icon(Icons.person_outline),
                ),
                items: const [
                  DropdownMenuItem(
                    value: 'user_a',
                    child: Text('Utilisateur de test A'),
                  ),
                  DropdownMenuItem(
                    value: 'user_b',
                    child: Text('Utilisateur de test B'),
                  ),
                ],
                onChanged: _loading
                    ? null
                    : (value) => setState(() => _userId = value ?? 'user_a'),
              ),
              const SizedBox(height: 12),
              if (_error != null) Reveal(child: _ErrorBanner(message: _error!)),
              ElevatedButton(
                onPressed: _loading ? null : _login,
                child: _loading
                    ? const SizedBox.square(
                        dimension: 22,
                        child: CircularProgressIndicator(
                          strokeWidth: 2,
                          color: Colors.white,
                        ),
                      )
                    : const Text('Se connecter'),
              ),
              const SizedBox(height: 16),
              const _DevelopmentNote(),
            ],
          ),
        ),
      ),
    );
  }

  Widget _brand(BuildContext context) => Image.asset(
    'assets/bea-lockup.png',
    height: 36,
    alignment: Alignment.centerLeft,
    fit: BoxFit.contain,
  );
}

class _DevelopmentNote extends StatelessWidget {
  const _DevelopmentNote();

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
            'Connexion de développement uniquement. Elle dépend de BEA_DEV_AUTH_ENABLED côté backend et ne constitue pas une authentification de production.',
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
