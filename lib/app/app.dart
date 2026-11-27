// Match the Material API used by the stable Flutter target.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';

import '../core/network/api_client.dart';
import '../core/network/api_exception.dart';
import '../core/storage/token_store.dart';
import '../features/auth/login_screen.dart';
import '../main.dart' show Intro;
import '../features/kyc/kyc_screen.dart';
import '../features/payments/payment_screen.dart';
import '../features/wallet/wallet_screen.dart';
import 'theme.dart';
import 'motion.dart';

class ConnectedBank extends StatefulWidget {
  const ConnectedBank({super.key});

  @override
  State<ConnectedBank> createState() => _ConnectedBankState();
}

class _ConnectedBankState extends State<ConnectedBank> {
  final _tokenStore = TokenStore();
  late final ApiClient _api;
  String? _userId;
  bool _restoring = true;
  bool _showLogin = false;
  bool _startKyc = false;
  int _tabIndex = 0;
  int _walletRevision = 0;
  String? _verificationSessionId;
  String? _kycState;
  int _authGeneration = 0;

  @override
  void initState() {
    super.initState();
    _api = ApiClient(tokenStore: _tokenStore, onUnauthorized: _expireSession);
    _restoreSession();
  }

  Future<void> _restoreSession() async {
    try {
      final (token, userId) = await _tokenStore.readSession();
      if (!mounted) return;
      if (token != null && userId != null) {
        setState(() {
          _userId = userId;
          _authGeneration++;
        });
      }
    } on ApiException {
      if (mounted) setState(() => _showLogin = true);
    } finally {
      if (mounted) setState(() => _restoring = false);
    }
  }

  Future<void> _expireSession() async {
    if (!mounted) return;
    setState(() {
      _userId = null;
      _showLogin = true;
      _verificationSessionId = null;
      _kycState = null;
      _authGeneration++;
    });
  }

  Future<void> _onLogin(String token, String userId) async {
    await _tokenStore.saveSession(token: token, userId: userId);
    if (!mounted) return;
    setState(() {
      _userId = userId;
      _tabIndex = _startKyc ? 1 : 0;
      _verificationSessionId = null;
      _kycState = null;
      _authGeneration++;
    });
  }

  Future<void> _logout() async {
    await _tokenStore.clear();
    if (!mounted) return;
    setState(() {
      _userId = null;
      _showLogin = true;
      _verificationSessionId = null;
      _kycState = null;
      _authGeneration++;
    });
  }

  void _setVerificationSession(String? sessionId, String? state) {
    setState(() {
      _verificationSessionId = sessionId;
      _kycState = state;
    });
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'BEA Mobile',
      debugShowCheckedModeBanner: false,
      theme: buildBeaTheme(),
      builder: (context, child) => ColoredBox(
        color: BeaColors.canvas,
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 480),
            child: SizedBox.expand(child: child ?? const SizedBox.shrink()),
          ),
        ),
      ),
      home: _restoring
          ? const _LoadingScreen()
          : _userId == null
          ? _showLogin
                ? LoginScreen(
                    api: _api,
                    onLogin: _onLogin,
                    onBack: () => setState(() => _showLogin = false),
                  )
                : Intro(
                    onStart: () => setState(() {
                      _startKyc = true;
                      _showLogin = true;
                    }),
                    onLogin: () => setState(() {
                      _startKyc = false;
                      _showLogin = true;
                    }),
                  )
          : _BankingShell(
              key: ValueKey(_authGeneration),
              api: _api,
              userId: _userId!,
              selectedIndex: _tabIndex,
              walletRevision: _walletRevision,
              onPaymentAuthorized: () => setState(() => _walletRevision++),
              onSelectTab: (index) => setState(() => _tabIndex = index),
              onLogout: () => _logout(),
              kycState: _kycState,
              verificationSessionId: _verificationSessionId,
              onVerificationSession: _setVerificationSession,
            ),
    );
  }
}

class _BankingShell extends StatelessWidget {
  const _BankingShell({
    super.key,
    required this.api,
    required this.userId,
    required this.selectedIndex,
    required this.walletRevision,
    required this.onPaymentAuthorized,
    required this.onSelectTab,
    required this.onLogout,
    required this.verificationSessionId,
    required this.kycState,
    required this.onVerificationSession,
  });

  final ApiClient api;
  final String userId;
  final int selectedIndex;
  final int walletRevision;
  final VoidCallback onPaymentAuthorized;
  final ValueChanged<int> onSelectTab;
  final VoidCallback onLogout;
  final String? verificationSessionId;
  final String? kycState;
  final void Function(String?, String?) onVerificationSession;

  @override
  Widget build(BuildContext context) {
    final pages = [
      WalletScreen(
        key: const ValueKey('wallet'),
        userId: userId,
        revision: walletRevision,
        kycState: kycState,
        api: api,
        onPayments: () => onSelectTab(2),
        onKyc: () => onSelectTab(1),
        onProfile: () => onSelectTab(3),
      ),
      KycScreen(
        key: const ValueKey('kyc'),
        api: api,
        onSessionChanged: onVerificationSession,
      ),
      PaymentScreen(
        key: const ValueKey('payments'),
        onAuthorized: onPaymentAuthorized,
        onVerify: () => onSelectTab(1),
        api: api,
        verificationSessionId: verificationSessionId,
      ),
      _ProfileScreen(userId: userId, onLogout: onLogout),
    ];

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Reveal(
          change: selectedIndex,
          child: IndexedStack(index: selectedIndex, children: pages),
        ),
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: selectedIndex,
        onDestinationSelected: onSelectTab,
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.home_outlined),
            selectedIcon: Icon(Icons.home),
            label: 'Accueil',
          ),
          NavigationDestination(
            icon: Icon(Icons.verified_user_outlined),
            selectedIcon: Icon(Icons.verified_user),
            label: 'Identité',
          ),
          NavigationDestination(
            icon: Icon(Icons.qr_code_2_outlined),
            selectedIcon: Icon(Icons.qr_code_2),
            label: 'Payer',
          ),
          NavigationDestination(
            icon: Icon(Icons.person_outline),
            selectedIcon: Icon(Icons.person),
            label: 'Profil',
          ),
        ],
      ),
    );
  }
}

class _ProfileScreen extends StatelessWidget {
  const _ProfileScreen({required this.userId, required this.onLogout});

  final String userId;
  final VoidCallback onLogout;

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.fromLTRB(22, 22, 22, 32),
      children: [
        const _BrandHeader(subtitle: 'Votre espace sécurisé'),
        const SizedBox(height: 24),
        Text(
          'Profil',
          style: Theme.of(
            context,
          ).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w800),
        ),
        const SizedBox(height: 14),
        Card(
          child: ListTile(
            leading: const CircleAvatar(
              backgroundColor: BeaColors.mist,
              child: Icon(Icons.person, color: BeaColors.navy),
            ),
            title: const Text('Session de développement'),
            subtitle: Text(userId),
          ),
        ),
        const SizedBox(height: 12),
        const _InfoBanner(
          icon: Icons.shield_outlined,
          text:
              'Prototype de démonstration. Les fonctions bancaires sont simulées par le backend.',
        ),
        const SizedBox(height: 24),
        OutlinedButton.icon(
          onPressed: onLogout,
          icon: const Icon(Icons.logout),
          label: const Text('Se déconnecter'),
          style: OutlinedButton.styleFrom(
            minimumSize: const Size.fromHeight(52),
          ),
        ),
      ],
    );
  }
}

class _LoadingScreen extends StatelessWidget {
  const _LoadingScreen();

  @override
  Widget build(BuildContext context) =>
      const Scaffold(body: Center(child: CircularProgressIndicator()));
}

class _BrandHeader extends StatelessWidget {
  const _BrandHeader({required this.subtitle});

  final String subtitle;

  @override
  Widget build(BuildContext context) => Row(
    children: [
      Container(
        width: 48,
        height: 48,
        decoration: BoxDecoration(
          color: BeaColors.navy,
          borderRadius: BorderRadius.circular(16),
        ),
        child: const Icon(Icons.account_balance, color: Colors.white),
      ),
      const SizedBox(width: 12),
      Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'BEA',
            style: Theme.of(context).textTheme.titleLarge?.copyWith(
              color: BeaColors.navy,
              fontWeight: FontWeight.w900,
              letterSpacing: 1.2,
            ),
          ),
          Text(
            subtitle,
            style: Theme.of(
              context,
            ).textTheme.bodySmall?.copyWith(color: BeaColors.muted),
          ),
        ],
      ),
    ],
  );
}

class _InfoBanner extends StatelessWidget {
  const _InfoBanner({required this.icon, required this.text});

  final IconData icon;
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
        Icon(icon, color: BeaColors.sea, size: 20),
        const SizedBox(width: 10),
        Expanded(
          child: Text(
            text,
            style: const TextStyle(
              color: BeaColors.navy,
              height: 1.4,
              fontSize: 13,
            ),
          ),
        ),
      ],
    ),
  );
}
