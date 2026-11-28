// Match the Material API used by the stable Flutter target.
// ignore: deprecated_member_use
import 'package:flutter/material.dart';
import 'package:shimmer/shimmer.dart';

import '../../app/bea_logo.dart';
import '../../app/private_visibility.dart';
import '../../app/theme.dart';
import '../../app/motion.dart';
import '../../core/network/api_client.dart';
import '../../core/network/api_exception.dart';
import 'wallet_model.dart';

class WalletScreen extends StatefulWidget {
  const WalletScreen({
    super.key,
    required this.api,
    required this.userId,
    this.revision = 0,
    required this.kycState,
    required this.onPayments,
    required this.onKyc,
    required this.onProfile,
  });

  final ApiClient api;
  final String userId;
  final int revision;
  final String? kycState;
  final VoidCallback onPayments;
  final VoidCallback onKyc;
  final VoidCallback onProfile;

  @override
  State<WalletScreen> createState() => _WalletScreenState();
}

class _WalletScreenState extends State<WalletScreen> with PrivateVisibility<WalletScreen> {
  WalletSnapshot? _wallet;
  String? _error;
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  int _loadGeneration = 0;

  @override
  void didUpdateWidget(covariant WalletScreen oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.revision != widget.revision) _load();
  }

  Future<void> _load() async {
    final generation = ++_loadGeneration;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final json = await widget.api.get('/api/v1/wallet');
      final wallet = WalletSnapshot.fromJson(json);
      if (mounted && generation == _loadGeneration) {
        setState(() => _wallet = wallet);
      }
    } on FormatException {
      if (mounted && generation == _loadGeneration) {
        setState(() => _error = 'Solde indisponible');
      }
    } on ApiException catch (error) {
      if (mounted && generation == _loadGeneration) {
        setState(() => _error = error.message);
      }
    } finally {
      if (mounted && generation == _loadGeneration) {
        setState(() => _loading = false);
      }
    }
  }

  String _money() {
    final amount = _wallet?.balance;
    if (amount == null) return '—';
    final parts = amount.split('.');
    final whole = parts.first.replaceAllMapped(
      RegExp(r'\B(?=(\d{3})+(?!\d))'),
      (match) => ' ',
    );
    final cents = parts.length == 2 ? parts.last.padRight(2, '0') : '00';
    return '$whole,$cents';
  }

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(22, 12, 22, 28),
        children: [
          Reveal(
            delay: const Duration(milliseconds: 30),
            child: _DashboardHeader(onProfile: widget.onProfile),
          ),
          const SizedBox(height: 24),
          Reveal(
            delay: const Duration(milliseconds: 75),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Bonjour, ${widget.userId}',
                  style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                    color: BeaColors.navy,
                    fontWeight: FontWeight.w800,
                    letterSpacing: -.6,
                  ),
                ),
                const SizedBox(height: 3),
                const Text(
                  'Bienvenue sur BEA Mobile',
                  style: TextStyle(
                    color: BeaColors.sea,
                    fontSize: 14,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 19),
          Reveal(
            delay: const Duration(milliseconds: 120),
            child: _BalanceCard(
              loading: _loading,
              error: _error,
              balance: privateValuesVisible ? _money() : '••• •••,••',
              currency: _wallet?.currency ?? 'DZD',
              status: _wallet?.status,
              visible: privateValuesVisible,
              onToggle: togglePrivateValues,
              onRetry: _load,
            ),
          ),
          const SizedBox(height: 19),
          Reveal(
            delay: const Duration(milliseconds: 165),
            child: Row(
              children: [
                Expanded(
                  child: _ActionTile(
                    icon: Icons.qr_code_scanner,
                    label: 'Paiements',
                    onTap: widget.onPayments,
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: _ActionTile(
                    icon: Icons.verified_user_outlined,
                    label: 'Identité',
                    onTap: widget.onKyc,
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: _ActionTile(
                    icon: Icons.refresh,
                    label: 'Actualiser',
                    onTap: _load,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 16),
          Card(
            child: ListTile(
              leading: const Icon(Icons.verified_user_outlined),
              title: const Text('Vérification d’identité'),
              subtitle: Text(
                widget.kycState?.replaceAll('_', ' ') ?? 'Ouvrir mon dossier',
              ),
              trailing: const Icon(Icons.chevron_right),
              onTap: widget.onKyc,
            ),
          ),
          const SizedBox(height: 26),
          Row(
            children: [
              Expanded(
                child: Text(
                  'Dernières opérations',
                  style: Theme.of(context).textTheme.titleMedium?.copyWith(
                    color: BeaColors.ink,
                    fontWeight: FontWeight.w800,
                    letterSpacing: -.2,
                  ),
                ),
              ),
              const Text(
                'Démo',
                style: TextStyle(
                  color: BeaColors.faint,
                  fontSize: 12,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          const _EmptyHistory(),
          const SizedBox(height: 15),
          const _SimulatedNotice(),
        ],
      ),
    );
  }
}

class _DashboardHeader extends StatelessWidget {
  const _DashboardHeader({required this.onProfile});

  final VoidCallback onProfile;

  @override
  Widget build(BuildContext context) => Row(
    children: [
      const BeaLogo(size: 44),
      const Spacer(),
      IconButton(
        tooltip: 'Profil',
        onPressed: onProfile,
        style: IconButton.styleFrom(
          backgroundColor: Colors.white,
          foregroundColor: BeaColors.navy,
          side: const BorderSide(color: BeaColors.line),
        ),
        icon: const Icon(Icons.person_outline),
      ),
    ],
  );
}

class _BalanceCard extends StatelessWidget {
  const _BalanceCard({
    required this.loading,
    required this.error,
    required this.balance,
    required this.currency,
    required this.status,
    required this.visible,
    required this.onToggle,
    required this.onRetry,
  });

  final bool loading;
  final String? error;
  final String balance;
  final String currency;
  final String? status;
  final bool visible;
  final VoidCallback onToggle;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.fromLTRB(20, 17, 18, 17),
    decoration: BoxDecoration(
      borderRadius: BorderRadius.circular(25),
      gradient: const LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        colors: [Color(0xFF08508F), BeaColors.navy, BeaColors.deepNavy],
      ),
      boxShadow: const [
        BoxShadow(
          color: Color(0x26063B70),
          blurRadius: 24,
          offset: Offset(0, 11),
        ),
      ],
    ),
    child: Stack(
      children: [
        Positioned(
          right: -18,
          bottom: -30,
          child: Image.asset(
            'assets/bea-icon.png',
            width: 155,
            opacity: const AlwaysStoppedAnimation(.08),
          ),
        ),
        Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Expanded(
                  child: Text(
                    'Portefeuille de démonstration',
                    style: TextStyle(
                      color: Colors.white70,
                      fontSize: 13,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
                IconButton(
                  visualDensity: VisualDensity.compact,
                  tooltip: visible ? 'Masquer le solde' : 'Afficher le solde',
                  onPressed: onToggle,
                  icon: Icon(
                    visible
                        ? Icons.visibility_outlined
                        : Icons.visibility_off_outlined,
                    color: Colors.white,
                    size: 20,
                  ),
                ),
              ],
            ),
            const SizedBox(height: 2),
            if (loading)
              SizedBox(
                height: 39,
                child: Align(
                  alignment: Alignment.centerLeft,
                  child: Shimmer.fromColors(
                    enabled: !MediaQuery.disableAnimationsOf(context),
                    period: const Duration(milliseconds: 1500),
                    baseColor: Colors.white.withValues(alpha: .16),
                    highlightColor: Colors.white.withValues(alpha: .58),
                    child: Container(
                      width: 168,
                      height: 24,
                      decoration: BoxDecoration(
                        color: Colors.white,
                        borderRadius: BorderRadius.circular(8),
                      ),
                    ),
                  ),
                ),
              )
            else if (error != null)
              Row(
                children: [
                  const Expanded(
                    child: Text(
                      'Solde momentanément indisponible',
                      style: TextStyle(color: Colors.white, fontSize: 14),
                    ),
                  ),
                  TextButton(
                    onPressed: onRetry,
                    child: const Text(
                      'Réessayer',
                      style: TextStyle(color: Color(0xFFBCEBFA)),
                    ),
                  ),
                ],
              )
            else
              BalanceReveal(
                value: (balance, visible),
                child: Text.rich(
                  TextSpan(
                    children: [
                      WidgetSpan(
                        alignment: PlaceholderAlignment.baseline,
                        baseline: TextBaseline.alphabetic,
                        child: AnimatedAmountText(
                          value: balance,
                          style: const TextStyle(
                            color: Colors.white,
                            fontSize: 31,
                            height: 1.1,
                            fontWeight: FontWeight.w800,
                            letterSpacing: -.7,
                          ),
                        ),
                      ),
                      TextSpan(
                        text: ' $currency',
                        style: const TextStyle(
                          color: Colors.white70,
                          fontSize: 14,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            const SizedBox(height: 19),
            Row(
              children: [
                Icon(
                  loading
                      ? Icons.sync
                      : error == null
                      ? Icons.account_balance_wallet_outlined
                      : Icons.info_outline,
                  size: 15,
                  color: error == null
                      ? const Color(0xFF4FE3B0)
                      : const Color(0xFFFFB86B),
                ),
                const SizedBox(width: 7),
                Text(
                  loading
                      ? 'Actualisation…'
                      : error == null
                      ? (status ?? '')
                      : 'Indisponible',
                  style: const TextStyle(
                    color: Colors.white70,
                    fontSize: 12,
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ],
            ),
          ],
        ),
      ],
    ),
  );
}

class _ActionTile extends StatelessWidget {
  const _ActionTile({
    required this.icon,
    required this.label,
    required this.onTap,
  });

  final IconData icon;
  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => PressFeedback(
    child: Material(
      color: Colors.white,
      borderRadius: BorderRadius.circular(18),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(18),
        child: Container(
          height: 94,
          padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 10),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(18),
            border: Border.all(color: BeaColors.line),
          ),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Container(
                width: 39,
                height: 39,
                decoration: const BoxDecoration(
                  color: BeaColors.mist,
                  shape: BoxShape.circle,
                ),
                child: Icon(icon, color: BeaColors.sea, size: 20),
              ),
              const SizedBox(height: 8),
              Text(
                label,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  color: BeaColors.ink,
                  fontSize: 11,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ],
          ),
        ),
      ),
    ),
  );
}

class _EmptyHistory extends StatelessWidget {
  const _EmptyHistory();

  @override
  Widget build(BuildContext context) => Container(
    width: double.infinity,
    padding: const EdgeInsets.fromLTRB(16, 18, 16, 18),
    decoration: BoxDecoration(
      color: Colors.white,
      borderRadius: BorderRadius.circular(22),
      border: Border.all(color: BeaColors.line),
    ),
    child: const Row(
      children: [
        CircleAvatar(
          backgroundColor: BeaColors.mist,
          child: Icon(Icons.receipt_long_outlined, color: BeaColors.sea),
        ),
        SizedBox(width: 12),
        Expanded(
          child: Text(
            'L’historique des opérations n’est pas disponible dans cette démo.',
            style: TextStyle(color: BeaColors.muted, fontSize: 12, height: 1.4),
          ),
        ),
      ],
    ),
  );
}

class _SimulatedNotice extends StatelessWidget {
  const _SimulatedNotice();

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.all(13),
    decoration: BoxDecoration(
      color: const Color(0xFFEAF4FB),
      borderRadius: BorderRadius.circular(16),
    ),
    child: const Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(Icons.info_outline, color: BeaColors.sea, size: 19),
        SizedBox(width: 9),
        Expanded(
          child: Text(
            'Compte de démonstration : solde et paiements simulés par le backend. Aucune opération BEA réelle.',
            style: TextStyle(color: BeaColors.navy, fontSize: 12, height: 1.4),
          ),
        ),
      ],
    ),
  );
}
