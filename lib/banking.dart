part of 'main.dart';

const transactions = [
  Operation(
    'Transfert à Amine B.',
    'Virement émis',
    '15:30',
    'Aujourd’hui',
    '5 000,00',
    Icons.north_east,
    type: 'Virement émis',
    party: 'Amine Bouzid',
    novemberDay: 27,
    reference: 'VIR-2511-7730-0412',
  ),
  Operation(
    'Salaire',
    'Virement reçu',
    '09:20',
    'Aujourd’hui',
    '75 000,00',
    Icons.south_west,
    type: 'Virement reçu',
    party: 'Sonatrach SPA',
    novemberDay: 27,
    reference: 'SAL-2511-0094-1188',
    incoming: true,
  ),
  Operation(
    'Paiement Marchand',
    'Café Le Milk Bar',
    '18:45',
    'Hier',
    '2 200,00',
    Icons.shopping_cart_outlined,
    type: 'Paiement marchand',
    party: 'Café Le Milk Bar',
    novemberDay: 26,
    reference: 'QRP-2511-3301-5520',
  ),
  Operation(
    'Sonelgaz',
    'Facture électricité',
    '11:02',
    'Hier',
    '4 380,00',
    Icons.bolt_outlined,
    type: 'Paiement de facture',
    party: 'Sonelgaz Distribution',
    novemberDay: 26,
    reference: 'FAC-2511-6621-0071',
  ),
  Operation(
    'Retrait DAB',
    'BEA Agence Didouche Mourad',
    '19:12',
    '24 novembre',
    '20 000,00',
    Icons.payments_outlined,
    type: 'Retrait d’espèces',
    party: 'DAB BEA 0418',
    novemberDay: 24,
    reference: 'DAB-2511-0418-7712',
  ),
  Operation(
    'Virement de Yasmine K.',
    'Virement reçu',
    '08:40',
    '24 novembre',
    '12 500,00',
    Icons.south_west,
    type: 'Virement reçu',
    party: 'Yasmine Kaci',
    novemberDay: 24,
    reference: 'VIR-2511-5106-2209',
    incoming: true,
  ),
  Operation(
    'Djezzy',
    'Recharge mobile',
    '13:27',
    '22 novembre',
    '1 000,00',
    Icons.phone_android,
    type: 'Paiement de facture',
    party: 'Djezzy',
    novemberDay: 22,
    reference: 'REC-2511-9930-1044',
  ),
];

class Operation {
  const Operation(
    this.name,
    this.detail,
    this.time,
    this.day,
    this.amount,
    this.icon, {
    required this.type,
    required this.party,
    required this.novemberDay,
    required this.reference,
    this.memo = '',
    this.incoming = false,
    this.date,
    this.transactionId,
    this.balanceAfter,
  });
  final String name, detail, time, day, amount;
  final String type, party, reference, memo;
  final int novemberDay;

  /// Real date of a server payment; `null` for the fixed November samples.
  final DateTime? date;

  /// Server transaction (connected mode): its receipt can be fetched.
  final String? transactionId;

  /// Wallet balance after this line, decimal string from the server.
  final String? balanceAfter;
  final IconData icon;
  final bool incoming;
  String get total => '${incoming ? '+' : '−'} $amount DZD';
}

// The prototype uses a fixed November statement and local session data.
class _DemoWallet extends ChangeNotifier {
  final recipients = [
    ('AB', 'Amine Bouzid', '5678', true),
    ('FB', 'Maman', '4321', true),
    ('YK', 'Yasmine K.', '2814', false),
  ];
  int spent = 0;
  int get available => 1248750 - spent;
  final operations = [...transactions];

  Operation? debit({
    required int amount,
    required String recipient,
    required bool merchant,
    required String memo,
  }) {
    if (amount <= 0 || amount > available) return null;
    final now = DateTime.now();
    final serial = (operations.length - transactions.length + 1)
        .toString()
        .padLeft(4, '0');
    final item = Operation(
      merchant ? recipient : 'Transfert à $recipient',
      merchant ? 'Paiement QR' : 'Virement émis',
      '${now.hour.toString().padLeft(2, '0')}:${now.minute.toString().padLeft(2, '0')}',
      'Aujourd’hui',
      '${formatWholeAmount(amount.toString())},00',
      merchant ? Icons.shopping_cart_outlined : Icons.north_east,
      type: merchant ? 'Paiement marchand' : 'Virement émis',
      party: recipient,
      novemberDay: 27,
      memo: memo,
      reference: '${merchant ? 'QRP' : 'VIR'}-2511-2700-$serial',
    );
    spent += amount;
    operations.insert(0, item);
    notifyListeners();
    return item;
  }
}

class _DemoWalletScope extends InheritedNotifier<_DemoWallet> {
  const _DemoWalletScope({required _DemoWallet wallet, required super.child})
    : super(notifier: wallet);
  static _DemoWallet of(BuildContext context) =>
      context.dependOnInheritedWidgetOfExactType<_DemoWalletScope>()!.notifier!;
}

class Banking extends StatefulWidget {
  const Banking({super.key, this.initialTab = 0});
  final int initialTab;
  @override
  State<Banking> createState() => _BankingState();
}

class _BankingState extends State<Banking> with PrivateVisibility<Banking> {
  static const accounts = [
    'Compte Courant',
    'Compte Épargne',
    'Compte Devises',
  ];
  _DemoWallet get wallet => _DemoWalletScope.of(context);

  /// Server data in connected mode; `null` for the design preview.
  _Live? get live => _Live.of(context);

  /// Connected mode has a single simulated DZD wallet.
  List<String> get accountNames =>
      live != null ? const ['Compte Courant'] : accounts;
  List<Operation> get operations => live?.operations ?? wallet.operations;

  List<String> get amounts => live != null
      ? [formatDecimalAmount(live!.wallet?.balance ?? '0.00')]
      : demoAmounts;
  List<String> get demoAmounts => [
    '${formatWholeAmount(wallet.available.toString())},00',
    '3 520 000,00',
    '2 450,00',
  ];
  static const endings = ['67 89', '04 12', '15 47'];
  late int tab = widget.initialTab;
  int account = 0, filter = 0;
  bool biometric = true, alerts = true;
  final unread = {0, 1};
  final search = TextEditingController();
  @override
  void dispose() {
    search.dispose();
    super.dispose();
  }

  DateTimeRange? period;
  int? lastSpent;
  double tabDirection = 1;
  double _scrollAmount = 0;

  bool _onScroll(ScrollNotification notification) {
    if (notification.depth != 0 || notification.metrics.axis != Axis.vertical) {
      return false;
    }
    final next = (notification.metrics.pixels / 40).clamp(0.0, 1.0).toDouble();
    if ((next - _scrollAmount).abs() > .025) {
      setState(() => _scrollAmount = next);
    }
    return false;
  }

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) _Live.read(context)?.refresh();
    });
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final spent = live?.revision ?? wallet.spent;
    if (lastSpent != null && spent != lastSpent) {
      tabDirection = -1;
      tab = 0;
    }
    lastSpent = spent;
  }

  int get currentShare =>
      (100 * wallet.available / (wallet.available + 3520000)).round();

  void select(int value) {
    if (value == 2) {
      open(context, const QrPayment());
      return;
    }
    if (value == 4 && live != null) {
      unawaited(live!.refresh());
    }
    if (value == tab) return;
    setState(() {
      tabDirection = value > tab ? 1 : -1;
      tab = value;
    });
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: paper,
    appBar: AppBar(
      backgroundColor: Color.lerp(
        Colors.white,
        const Color(0xfff5f8fc),
        _scrollAmount,
      ),
      surfaceTintColor: Colors.transparent,
      elevation: 3 * _scrollAmount,
      shadowColor: navy.withValues(alpha: .12 * _scrollAmount),
      titleSpacing: 24,
      actionsPadding: const EdgeInsets.only(right: 20),
      title: tab == 0
          ? const BeaLogo(size: 44, heroTag: beaBrandHeroTag)
          : Text(
              tab == 1
                  ? 'Mes comptes'
                  : tab == 3
                  ? 'Historique'
                  : 'Mon profil',
            ),
      actions: [
        if (tab != 0) const BeaLogo(size: 36, heroTag: beaBrandHeroTag),
        if (tab == 0) ...[
          // The sample notifications have no server equivalent.
          if (live == null)
            IconButton(
              tooltip: 'Notifications',
              icon: Badge(
                isLabelVisible: unread.isNotEmpty,
                child: assetIcon('bell'),
              ),
              onPressed: notifications,
            ),
          IconButton(
            tooltip: 'Profil',
            onPressed: () => select(4),
            icon: assetIcon('user'),
          ),
        ],
        if (tab == 1)
          IconButton(
            tooltip: 'Ouvrir un compte',
            onPressed: () => open(context, const AccountOpening()),
            icon: const Icon(Icons.add_circle_outline),
          ),
        if (tab == 3)
          IconButton(
            tooltip: 'Choisir une période',
            onPressed: choosePeriod,
            icon: const Icon(Icons.calendar_today_outlined),
          ),
      ],
    ),
    body: NotificationListener<ScrollNotification>(
      onNotification: _onScroll,
      child: Reveal(
        change: tab,
        from: Offset(18 * tabDirection, 0),
        child: ListView(
          key: PageStorageKey(tab),
          padding: const EdgeInsets.fromLTRB(24, 14, 24, 32),
          children: switch (tab) {
            0 => dashboard(),
            1 => accountPage(),
            3 => history(),
            _ => profile(),
          },
        ),
      ),
    ),
    bottomNavigationBar: Material(
      color: Colors.transparent,
      elevation: 12,
      child: Stack(
        clipBehavior: Clip.none,
        children: [
          Positioned.fill(
            child: ClipRect(
              child: BackdropFilter(
                filter: ImageFilter.blur(sigmaX: 18, sigmaY: 18),
                child: DecoratedBox(
                  decoration: BoxDecoration(
                    color: Colors.white.withValues(alpha: .78),
                    border: Border(
                      top: BorderSide(
                        color: Colors.white.withValues(alpha: .85),
                      ),
                    ),
                    boxShadow: const [
                      BoxShadow(
                        color: Color(0x1f063b70),
                        blurRadius: 18,
                        offset: Offset(0, -4),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),
          SafeArea(
            top: false,
            child: Stack(
              clipBehavior: Clip.none,
              children: [
                Row(
                  children: [
                    for (final (i, label, icon) in const [
                      (0, 'Accueil', Icons.home_outlined),
                      (1, 'Comptes', Icons.account_balance_wallet_outlined),
                      (2, 'Payer par QR', Icons.qr_code_scanner),
                      (3, 'Transactions', Icons.receipt_long_outlined),
                      (4, 'Profil', Icons.person_outline),
                    ])
                      Expanded(
                        child: i == 2
                            ? Transform.translate(
                                offset: const Offset(0, -16),
                                child: Center(
                                  heightFactor: 1,
                                  child: PressFeedback(
                                    child: Container(
                                      decoration: BoxDecoration(
                                        shape: BoxShape.circle,
                                        border: Border.all(
                                          color: Colors.white,
                                          width: 5,
                                        ),
                                        boxShadow: const [
                                          BoxShadow(
                                            color: Color(0x45063b70),
                                            blurRadius: 15,
                                            offset: Offset(0, 6),
                                          ),
                                        ],
                                      ),
                                      child: IconButton.filled(
                                        onPressed: () => select(i),
                                        tooltip: label,
                                        style: IconButton.styleFrom(
                                          backgroundColor: navy,
                                          foregroundColor: Colors.white,
                                          minimumSize: const Size.square(56),
                                        ),
                                        icon: assetIcon(
                                          'scan',
                                          size: 26,
                                          color: Colors.white,
                                        ),
                                      ),
                                    ),
                                  ),
                                ),
                              )
                            : InkWell(
                                onTap: () => select(i),
                                child: Padding(
                                  padding: const EdgeInsets.symmetric(
                                    vertical: 10,
                                  ),
                                  child: Column(
                                    mainAxisSize: MainAxisSize.min,
                                    children: [
                                      AnimatedSlide(
                                        duration: const Duration(
                                          milliseconds: 300,
                                        ),
                                        curve: Curves.easeOutBack,
                                        offset: tab == i
                                            ? const Offset(0, -.10)
                                            : Offset.zero,
                                        child: AnimatedContainer(
                                          duration: const Duration(
                                            milliseconds: 300,
                                          ),
                                          curve: Curves.easeOutBack,
                                          padding: const EdgeInsets.symmetric(
                                            horizontal: 9,
                                            vertical: 4,
                                          ),
                                          decoration: BoxDecoration(
                                            color: tab == i
                                                ? const Color(0xffeaf6fa)
                                                : Colors.transparent,
                                            borderRadius: BorderRadius.circular(
                                              tab == i ? 14 : 20,
                                            ),
                                          ),
                                          child: AnimatedScale(
                                            duration: const Duration(
                                              milliseconds: 300,
                                            ),
                                            curve: Curves.easeOutBack,
                                            scale: tab == i ? 1.08 : 1,
                                            child: i == 1
                                                ? assetIcon(
                                                    'accounts',
                                                    size: 22,
                                                    color: tab == i
                                                        ? navy
                                                        : muted,
                                                  )
                                                : bankingIcon(
                                                    icon,
                                                    size: 22,
                                                    color: tab == i
                                                        ? navy
                                                        : muted,
                                                  ),
                                          ),
                                        ),
                                      ),
                                      const SizedBox(height: 4),
                                      Text(
                                        label,
                                        maxLines: 1,
                                        overflow: TextOverflow.ellipsis,
                                        style: TextStyle(
                                          fontSize: 10,
                                          color: tab == i ? navy : muted,
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                              ),
                      ),
                  ],
                ),
                Positioned(
                  left: 0,
                  right: 0,
                  bottom: 1,
                  child: IgnorePointer(
                    child: AnimatedAlign(
                      duration: const Duration(milliseconds: 300),
                      curve: Curves.easeOutBack,
                      alignment: AlignmentDirectional(-1 + tab * .5, 0),
                      child: FractionallySizedBox(
                        widthFactor: .2,
                        child: Center(
                          child: Container(
                            width: 20,
                            height: 3,
                            decoration: BoxDecoration(
                              color: navy,
                              borderRadius: BorderRadius.circular(2),
                            ),
                          ),
                        ),
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    ),
  );

  List<Widget> dashboard() => [
    heading(live == null ? 'Bonjour, Ahmed' : 'Bonjour'),
    const SizedBox(height: 6),
    caption(
      live == null
          ? 'Bienvenue sur BEA Mobile'
          : 'Serveur de développement · ${live!.bank.userLabel} · solde simulé',
    ),
    const SizedBox(height: 19),
    Container(
      padding: const EdgeInsets.fromLTRB(20, 13, 20, 24),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(23),
        gradient: const LinearGradient(
          colors: [Color(0xff0b4f90), navy, Color(0xff03244a)],
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
        ),
        boxShadow: const [
          BoxShadow(
            color: Color(0x32183964),
            blurRadius: 22,
            offset: Offset(0, 11),
          ),
        ],
      ),
      child: Stack(
        children: [
          Positioned(
            right: -18,
            bottom: -39,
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
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  PopupMenuButton<int>(
                    onSelected: (value) => setState(() => account = value),
                    itemBuilder: (_) => [
                      for (var i = 0; i < accountNames.length; i++)
                        PopupMenuItem(value: i, child: Text(accountNames[i])),
                    ],
                    child: Row(
                      children: [
                        Text(
                          accountNames[account],
                          style: const TextStyle(color: Colors.white),
                        ),
                        assetIcon('expand', size: 16, color: Colors.white70),
                      ],
                    ),
                  ),
                  balanceVisibilityButton(color: Colors.white70),
                ],
              ),
              if (live != null && live!.wallet == null)
                Text(
                  live!.error ?? 'Chargement du solde…',
                  style: const TextStyle(color: Colors.white, fontSize: 15),
                )
              else if (privateValuesVisible)
                BalanceReveal(
                  value: (account, amounts[account]),
                  child: FittedBox(
                    fit: BoxFit.scaleDown,
                    alignment: Alignment.centerLeft,
                    child: Text.rich(
                      TextSpan(
                        style: const TextStyle(
                          color: Colors.white,
                          fontSize: 34,
                          fontWeight: FontWeight.w800,
                          letterSpacing: -1.2,
                        ),
                        children: [
                          WidgetSpan(
                            alignment: PlaceholderAlignment.baseline,
                            baseline: TextBaseline.alphabetic,
                            child: AnimatedAmountText(
                              value: amounts[account],
                              style: const TextStyle(
                                color: Colors.white,
                                fontSize: 34,
                                fontWeight: FontWeight.w800,
                                letterSpacing: -1.2,
                              ),
                              fractionStyle: const TextStyle(
                                fontSize: 22,
                                color: Colors.white70,
                              ),
                            ),
                          ),
                          TextSpan(
                            text: account == 2 ? '  EUR' : '  DZD',
                            style: const TextStyle(
                              fontSize: 15,
                              color: Colors.white70,
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                )
              else
                const Text(
                  '••••••••',
                  style: TextStyle(color: Colors.white, fontSize: 32),
                ),
              const SizedBox(height: 17),
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Expanded(
                    child: Text(
                      'N° compte · •••• ${const ['1234', '5521', '1547'][account]}',
                      style: const TextStyle(
                        color: Colors.white70,
                        fontSize: 12,
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  const Text(
                    '●  Actif',
                    style: TextStyle(color: Color(0xff9bdfc8), fontSize: 12),
                  ),
                ],
              ),
            ],
          ),
        ],
      ),
    ),
    const SizedBox(height: 20),
    Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        action('Payer par QR', Icons.qr_code_scanner, () => select(2)),
        action(
          'Transférer',
          Icons.swap_horiz,
          () => open(context, const Transfers()),
        ),
        action(
          'Mes comptes',
          Icons.account_balance_wallet_outlined,
          () => select(1),
        ),
        action('Historique', Icons.history, () => select(3)),
      ],
    ),
    const SizedBox(height: 19),
    Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: [
        const Expanded(
          child: Text(
            'Dernières opérations',
            style: TextStyle(fontSize: 17, fontWeight: FontWeight.w800),
          ),
        ),
        TextButton(
          onPressed: () => select(3),
          child: const Text('Voir tout →'),
        ),
      ],
    ),
    if (live != null && operations.isEmpty)
      panel(
        caption(
          live!.loading ? 'Chargement…' : 'Aucune opération pour le moment.',
        ),
      )
    else
      operationList(operations.take(4)),
    const SizedBox(height: 16),
    if (live != null && live!.enrolled != true)
      panel(
        ListTile(
          contentPadding: EdgeInsets.zero,
          leading: roundIcon(Icons.verified_user_outlined),
          title: const Text('Biométrie non enrôlée'),
          subtitle: const Text(
            'Ouvrez un compte pour enregistrer votre visage et confirmer vos paiements.',
          ),
          onTap: () => open(context, const AccountOpening()),
        ),
      )
    else
      panel(
        ListTile(
          contentPadding: EdgeInsets.zero,
          leading: roundIcon(Icons.verified_user_outlined, color: green),
          title: const Text('Votre compte est sécurisé'),
          subtitle: const Text('Grâce à la vérification biométrique'),
          onTap: () => select(4),
        ),
      ),
  ];

  Future<void> notifications() => showModalBottomSheet<void>(
    context: context,
    backgroundColor: Colors.white,
    showDragHandle: true,
    sheetAnimationStyle: sheetMotion(context),
    builder: (sheet) => StatefulBuilder(
      builder: (context, updateSheet) {
        void read(void Function() change) {
          setState(change);
          updateSheet(() {});
        }

        return SafeArea(
          child: ListView(
            shrinkWrap: true,
            padding: const EdgeInsets.fromLTRB(24, 0, 24, 24),
            children: [
              Row(
                children: [
                  const BeaLogo(size: 32),
                  const SizedBox(width: 8),
                  Expanded(child: heading('Notifications', size: 22)),
                  IconButton(
                    tooltip: 'Tout marquer comme lu',
                    onPressed: () => read(unread.clear),
                    icon: const Icon(Icons.done_all),
                  ),
                ],
              ),
              caption('${unread.length} non lues'),
              const SizedBox(height: 10),
              for (final (idx, title, body, time, icon) in const [
                (
                  0,
                  'Salaire reçu',
                  '+ 75 000,00 DZD crédités sur votre Compte Courant.',
                  '09:20',
                  Icons.south_west,
                ),
                (
                  1,
                  'Nouvelle connexion',
                  'Connexion par Face ID depuis cet appareil.',
                  'Hier',
                  Icons.verified_user_outlined,
                ),
                (
                  2,
                  'Facture disponible',
                  'Votre facture Sonelgaz de novembre est disponible.',
                  '24 nov.',
                  Icons.receipt_long_outlined,
                ),
              ])
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  onTap: () => read(() => unread.remove(idx)),
                  leading: roundIcon(icon),
                  title: Text(
                    title,
                    style: const TextStyle(
                      fontSize: 14,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  subtitle: Text(
                    body,
                    style: const TextStyle(fontSize: 12, color: muted),
                  ),
                  trailing: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(
                        time,
                        style: const TextStyle(fontSize: 10, color: muted),
                      ),
                      if (unread.contains(idx))
                        const Icon(Icons.circle, size: 7, color: teal),
                    ],
                  ),
                ),
            ],
          ),
        );
      },
    ),
  );

  Widget action(String label, IconData icon, VoidCallback onTap) => Expanded(
    child: Padding(
      padding: const EdgeInsets.symmetric(horizontal: 4),
      child: PressFeedback(
        child: Material(
          color: Colors.white,
          borderRadius: BorderRadius.circular(15),
          child: InkWell(
            onTap: onTap,
            borderRadius: BorderRadius.circular(15),
            child: ConstrainedBox(
              constraints: const BoxConstraints(minHeight: 94),
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  roundIcon(icon),
                  const SizedBox(height: 5),
                  Text(
                    label == 'Payer par QR'
                        ? 'Payer par\nQR'
                        : label == 'Mes comptes'
                        ? 'Mes\ncomptes'
                        : label,
                    textAlign: TextAlign.center,
                    style: const TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w600,
                      letterSpacing: 0,
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    ),
  );

  Widget operationList(
    Iterable<Operation> operations, {
    bool details = false,
  }) => panel(
    Column(
      children: [
        for (final (index, item) in operations.indexed) ...[
          if (index > 0)
            const Divider(
              indent: 16,
              endIndent: 16,
              height: 1,
              color: Color(0xffedf1f5),
            ),
          ListTile(
                contentPadding: const EdgeInsets.symmetric(horizontal: 12),
                minLeadingWidth: 30,
                horizontalTitleGap: 10,
                leading: roundIcon(
                  item.icon,
                  color: item.incoming ? green : navy,
                ),
                title: Text(
                  item.name,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.w600,
                  ),
                ),
                subtitle: Text(
                  '${details ? item.detail : item.day} · ${item.time}',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(color: muted, fontSize: 11),
                ),
                trailing: Text(
                  item.total,
                  style: TextStyle(
                    fontSize: 12.5,
                    letterSpacing: -.2,
                    color: item.incoming ? green : ink,
                    fontWeight: FontWeight.w800,
                  ),
                ),
                onTap: () => showReceipt(
                  context,
                  item,
                  // Connected: the payer's receipt lists what protected it.
                  receipt: live != null && item.transactionId != null
                      ? live!.bank.receipt(item.transactionId!)
                      : null,
                ),
              )
              .animate(
                delay: Duration(milliseconds: index < 5 ? index * 35 : 175),
              )
              .fadeIn(duration: 220.ms, curve: Curves.easeOutCubic)
              .slideY(
                begin: .08,
                end: 0,
                duration: 220.ms,
                curve: Curves.easeOutCubic,
              )
              .blurXY(
                begin: 3.5,
                end: 0,
                duration: 220.ms,
                curve: Curves.easeOutCubic,
              ),
        ],
      ],
    ),
    padding: const EdgeInsets.symmetric(vertical: 5),
  );

  Widget balanceVisibilityButton({Color color = navy}) => IconButton(
    onPressed: togglePrivateValues,
    tooltip: privateValuesVisible ? 'Masquer le solde' : 'Afficher le solde',
    icon: assetIcon(
      privateValuesVisible ? 'eye' : 'hidden',
      size: 19,
      color: color,
    ),
  );

  List<Widget> accountPage() => [
    panel(
      Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [eyebrow('AVOIRS TOTAUX'), balanceVisibilityButton()],
          ),
          const SizedBox(height: 10),
          if (!privateValuesVisible)
            heading('••••••••')
          else
            heading(
              live != null
                  ? '${amounts.first} DZD'
                  : '${formatWholeAmount((wallet.available + 3520000).toString())},00 DZD',
            ),
          if (live != null)
            caption('Portefeuille simulé du serveur de développement')
          else if (privateValuesVisible) ...[
            const SizedBox(height: 17),
            TweenAnimationBuilder<double>(
              tween: Tween(begin: 0, end: currentShare / 100),
              duration: const Duration(milliseconds: 650),
              curve: Curves.easeOutCubic,
              builder: (context, progress, child) => LinearProgressIndicator(
                value: progress,
                color: navy,
                backgroundColor: teal,
                borderRadius: const BorderRadius.all(Radius.circular(10)),
              ),
            ),
            const SizedBox(height: 9),
            caption(
              '● Courant · $currentShare %     ● Épargne · ${100 - currentShare} %',
            ),
          ],
        ],
      ),
    ),
    const SizedBox(height: 15),
    panel(
      Column(
        children: [
          for (var i = 0; i < accountNames.length; i++)
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: roundIcon(
                const [
                  Icons.account_balance_wallet_outlined,
                  Icons.account_balance_outlined,
                  Icons.language,
                ][i],
              ),
              title: Text(accounts[i]),
              subtitle: Row(
                children: [
                  Flexible(child: Text('RIP •••• ${endings[i]}')),
                  IconButton(
                    visualDensity: VisualDensity.compact,
                    tooltip: 'Copier le RIP de démonstration',
                    icon: const Icon(Icons.copy, size: 15),
                    onPressed: () {
                      Clipboard.setData(
                        ClipboardData(text: 'RIP •••• ${endings[i]}'),
                      );
                      message(context, 'RIP de démonstration copié');
                    },
                  ),
                ],
              ),
              trailing: Text(
                '${privateValuesVisible ? amounts[i] : '••••••••'}\n${i == 2 ? 'EUR' : 'DZD'}',
                textAlign: TextAlign.right,
                style: const TextStyle(
                  color: navy,
                  fontSize: 12,
                  fontWeight: FontWeight.w700,
                ),
              ),
            ),
        ],
      ),
    ),
    const SizedBox(height: 23),
    _CardSection(
      storagePrefix: live == null
          ? 'bea_demo_card'
          : 'bea_card_${AppConfig.apiBaseUrl}_${live!.bank.userLabel}',
      visibleBalance: privateValuesVisible,
      demoLimit: live == null,
    ),
  ];

  Future<void> choosePeriod() async {
    final now = DateTime.now();
    final range = await showDateRangePicker(
      context: context,
      firstDate: live != null ? DateTime(now.year - 1) : DateTime(2025, 11, 1),
      lastDate: live != null ? now : DateTime(2025, 11, 30),
      initialDateRange: period,
    );
    if (mounted && range != null) setState(() => period = range);
  }

  List<Widget> history() {
    // Ignore grouping spaces so a pasted amount matches its displayed value.
    String searchable(String value) =>
        value.toLowerCase().replaceAll(RegExp(r'[\s\u202f\u00a0]+'), '');
    final query = searchable(search.text);
    final visible = operations.where((t) {
      final when = t.date;
      final date = when != null
          ? DateTime(when.year, when.month, when.day)
          : DateTime(2025, 11, t.novemberDay);
      return (period == null ||
              (!date.isBefore(period!.start) && !date.isAfter(period!.end))) &&
          (filter == 0 || t.incoming == (filter == 1)) &&
          searchable(
            '${t.name} ${t.detail} ${t.party} ${t.amount} ${t.reference} ${t.memo}',
          ).contains(query);
    }).toList();
    return [
      TextFormField(
        controller: search,
        textInputAction: TextInputAction.search,
        onChanged: (_) => setState(() {}),
        decoration: InputDecoration(
          prefixIcon: const Icon(Icons.search),
          suffixIcon: search.text.isEmpty
              ? null
              : IconButton(
                  tooltip: 'Effacer la recherche',
                  icon: const Icon(Icons.close_rounded, size: 18),
                  onPressed: () => setState(search.clear),
                ),
          hintText: 'Rechercher une opération…',
          fillColor: Colors.white,
        ),
      ),
      Wrap(
        spacing: 8,
        children: [
          for (final (i, label) in const [
            (0, 'Tout'),
            (1, 'Entrées'),
            (2, 'Sorties'),
          ])
            ChoiceChip(
              label: Text(
                label,
                style: TextStyle(
                  fontSize: 12,
                  color: filter == i ? Colors.white : muted,
                  fontWeight: FontWeight.w600,
                ),
              ),
              shape: const StadiumBorder(),
              showCheckmark: false,
              side: BorderSide.none,
              backgroundColor: paper,
              selectedColor: navy,
              selected: filter == i,
              onSelected: (_) => setState(() => filter = i),
            ),
          if (period != null)
            InputChip(
              label: Text(
                live != null
                    ? '${formatDate(period!.start)} – ${formatDate(period!.end)}'
                    : '${period!.start.day}–${period!.end.day} nov.',
              ),
              onDeleted: () => setState(() => period = null),
            ),
        ],
      ),
      const SizedBox(height: 9),
      // The November totals are sample figures; connected mode lists only
      // the operations the server executed (refused attempts debit nothing).
      if (live != null)
        caption('Opérations exécutées par le serveur (portefeuille simulé).')
      else
        Row(
          children: [
            Expanded(
              child: panel(
                const Text(
                  'Entrées · nov.\n+ 87 500,00',
                  style: TextStyle(color: green),
                ),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: panel(
                Text(
                  'Sorties · nov.\n− ${formatWholeAmount((32580 + wallet.spent).toString())},00',
                ),
              ),
            ),
          ],
        ),
      if (visible.isEmpty)
        Padding(
          padding: const EdgeInsets.only(top: 18),
          child: panel(
            Column(
              children: [
                roundIcon(Icons.search_off_rounded),
                const SizedBox(height: 12),
                heading('Aucune opération trouvée', size: 17),
                const SizedBox(height: 6),
                const Text(
                  'Essayez un nom, un montant ou une référence.',
                  textAlign: TextAlign.center,
                  style: TextStyle(color: muted, fontSize: 13),
                ),
                TextButton(
                  onPressed: () => setState(() {
                    search.clear();
                    filter = 0;
                    period = null;
                  }),
                  child: const Text('Réinitialiser les filtres'),
                ),
              ],
            ),
          ),
        ),
      for (final day in visible.map((item) => item.day).toSet()) ...[
        const SizedBox(height: 17),
        eyebrow(day.toUpperCase()),
        const SizedBox(height: 8),
        operationList(visible.where((t) => t.day == day), details: true),
      ],
    ];
  }

  Widget setting(
    String title,
    String subtitle,
    bool value,
    ValueChanged<bool> change,
  ) => SwitchListTile(
    contentPadding: EdgeInsets.zero,
    secondary: roundIcon(switch (title) {
      'Connexion biométrique' => Icons.face_retouching_natural,
      'Alertes d’opérations' => Icons.notifications_none,
      'Paiements en ligne' => Icons.language,
      'Sans contact' => Icons.contactless_outlined,
      _ => Icons.lock_outline,
    }),
    title: Text(
      title,
      style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600),
    ),
    subtitle: Text(
      subtitle,
      style: const TextStyle(fontSize: 11, color: muted),
    ),
    value: value,
    onChanged: change,
  );

  List<Widget> profile() => [
    panel(
      Row(
        children: [
          portrait(32),
          const SizedBox(width: 14),
          if (live != null)
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    live!.profile?.fullName ?? live!.bank.userLabel,
                    style: const TextStyle(
                      fontSize: 18,
                      fontWeight: FontWeight.w800,
                    ),
                  ),
                  Text(
                    live!.profile?.customerNumber ??
                        'Connexion de démonstration (serveur de développement)',
                    style: const TextStyle(color: muted),
                  ),
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 8,
                    runSpacing: 6,
                    children: [
                      live!.enrolled == true
                          ? const _Verified('Biométrie enrôlée')
                          : caption('Biométrie non enrôlée'),
                      if (live!.profile != null)
                        switch (live!.profile!.kycBadge) {
                          'PENDING_REVIEW' => Container(
                            padding: const EdgeInsets.symmetric(
                              horizontal: 10,
                              vertical: 4,
                            ),
                            decoration: BoxDecoration(
                              color: Colors.amber.withValues(alpha: .16),
                              borderRadius: BorderRadius.circular(20),
                            ),
                            child: const Text(
                              'Examen manuel en cours',
                              style: TextStyle(
                                fontSize: 12,
                                fontWeight: FontWeight.w700,
                                color: Color(0xFFB45309),
                              ),
                            ),
                          ),
                          'REJECTED' => Container(
                            padding: const EdgeInsets.symmetric(
                              horizontal: 10,
                              vertical: 4,
                            ),
                            decoration: BoxDecoration(
                              color: Colors.red.withValues(alpha: .14),
                              borderRadius: BorderRadius.circular(20),
                            ),
                            child: const Text(
                              'Vérification refusée',
                              style: TextStyle(
                                fontSize: 12,
                                fontWeight: FontWeight.w700,
                                color: Color(0xFFB91C1C),
                              ),
                            ),
                          ),
                          _ => const _Verified('Identité validée'),
                        },
                    ],
                  ),
                ],
              ),
            )
          else
            const Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  'Ahmed Benali',
                  style: TextStyle(fontSize: 18, fontWeight: FontWeight.w800),
                ),
                Text('+213 6•• •• •• 45', style: TextStyle(color: muted)),
                SizedBox(height: 8),
                _Verified('Identité vérifiée'),
              ],
            ),
        ],
      ),
    ),
    const SizedBox(height: 22),
    eyebrow('SÉCURITÉ'),
    const SizedBox(height: 9),
    panel(
      Column(
        children: [
          // A local Face ID / fingerprint toggle has no effect on the server.
          if (live == null)
            setting(
              'Connexion biométrique',
              'Face ID et empreinte digitale',
              biometric,
              (value) async {
                if (!value &&
                    !await bankPrompt(
                      context,
                      title: 'Désactiver la connexion biométrique ?',
                      body:
                          'Ce réglage sera désactivé dans votre profil de démonstration.',
                      action: 'Désactiver',
                      icon: Icons.fingerprint,
                      caution: true,
                    )) {
                  return;
                }
                if (mounted) setState(() => biometric = value);
              },
            ),
          setting(
            'Alertes d’opérations',
            'Notification à chaque mouvement',
            alerts,
            (value) => setState(() => alerts = value),
          ),
        ],
      ),
    ),
    const SizedBox(height: 22),
    eyebrow('COMPTE'),
    const SizedBox(height: 9),
    panel(
      Column(
        children: [
          for (final (icon, title, detail) in const [
            (
              Icons.person_outline,
              'Informations personnelles',
              'Ahmed Benali · Alger',
            ),
            (
              Icons.lock_outline,
              'Modifier le code secret',
              'Disponible avec une connexion au service bancaire.',
            ),
            (Icons.smartphone, 'Appareils de confiance', '1 appareil'),
            (Icons.language, 'Langue', 'Français'),
            (
              Icons.palette_outlined,
              'Crédits des icônes',
              'Uicons by Flaticon · https://www.flaticon.com/uicons',
            ),
            (
              Icons.help_outline,
              'Aide et support',
              'Banque Extérieure d’Algérie',
            ),
          ])
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: roundIcon(icon),
              title: Text(title),
              trailing: const Icon(Icons.chevron_right),
              onTap: () => info(context, title, detail),
            ),
        ],
      ),
    ),
    const SizedBox(height: 10),
    OutlinedButton(
      onPressed: () async {
        if (!await bankPrompt(
          context,
          title: 'Se déconnecter ?',
          body: 'Votre session sera fermée sur cet appareil.',
          action: 'Se déconnecter',
          icon: Icons.logout,
        )) {
          return;
        }
        if (!mounted) return;
        final connected = _Live.read(context);
        if (connected != null) {
          try {
            await connected.bank.signOut();
          } on ApiException catch (e) {
            if (mounted) message(context, e.message);
            return;
          }
          if (!mounted) return;
          connected.clear();
        }
        Navigator.of(context).pushAndRemoveUntil(
          MaterialPageRoute(builder: (_) => const Intro()),
          (_) => false,
        );
      },
      child: const Text('Se déconnecter'),
    ),
    const SizedBox(height: 7),
    Center(
      child: caption(
        'BEA Mobile · Version 3.2.0 · Banque Extérieure d’Algérie',
      ),
    ),
  ];
}

class Transfers extends StatefulWidget {
  const Transfers({super.key});
  @override
  State<Transfers> createState() => _TransfersState();
}

class _TransfersState extends State<Transfers> {
  bool favorites = true;
  final search = TextEditingController();
  @override
  void dispose() {
    search.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (_Live.of(context) != null) return connectedTransfers();
    final recipients = _DemoWalletScope.of(context).recipients;
    final visible = recipients
        .where(
          (r) =>
              (!favorites || r.$4) &&
              ('${r.$2} ${r.$3}').toLowerCase().contains(
                search.text.trim().toLowerCase(),
              ),
        )
        .toList();
    return Scaffold(
      backgroundColor: paper,
      appBar: AppBar(
        actions: const [beaHeaderLogo],
        centerTitle: true,
        title: const Text(
          'Virements',
          style: TextStyle(color: ink, fontSize: 16),
        ),
      ),
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(22),
          child: Column(
            children: [
              TextField(
                controller: search,
                textInputAction: TextInputAction.search,
                onChanged: (_) => setState(() {}),
                decoration: const InputDecoration(
                  filled: true,
                  fillColor: Colors.white,
                  prefixIcon: Icon(Icons.search),
                  hintText: 'Rechercher un bénéficiaire…',
                ),
              ),
              const SizedBox(height: 12),
              SegmentedButton<bool>(
                segments: const [
                  ButtonSegment(value: true, label: Text('Favoris')),
                  ButtonSegment(value: false, label: Text('Tous')),
                ],
                selected: {favorites},
                onSelectionChanged: (v) => setState(() => favorites = v.single),
                showSelectedIcon: false,
                expandedInsets: EdgeInsets.zero,
                style: SegmentedButton.styleFrom(
                  selectedBackgroundColor: navy,
                  selectedForegroundColor: Colors.white,
                  backgroundColor: Colors.white,
                  side: const BorderSide(color: Color(0xffdbe4ed)),
                ),
              ),
              const SizedBox(height: 16),
              Expanded(
                child: ListView(
                  children: [
                    if (visible.isEmpty)
                      Padding(
                        padding: const EdgeInsets.all(18),
                        child: Column(
                          children: [
                            roundIcon(
                              search.text.isEmpty
                                  ? Icons.star_outline
                                  : Icons.search_off,
                            ),
                            const SizedBox(height: 10),
                            Text(
                              search.text.isEmpty
                                  ? 'Aucun bénéficiaire favori'
                                  : 'Aucun bénéficiaire trouvé',
                            ),
                            TextButton(
                              onPressed: () => setState(() {
                                search.clear();
                                favorites = false;
                              }),
                              child: const Text('Voir tous les bénéficiaires'),
                            ),
                          ],
                        ),
                      )
                    else
                      panel(
                        Column(
                          children: [
                            for (final (i, r) in visible.indexed) ...[
                              if (i > 0) const Divider(height: 1),
                              ListTile(
                                contentPadding: const EdgeInsets.symmetric(
                                  horizontal: 12,
                                  vertical: 3,
                                ),
                                leading: CircleAvatar(
                                  backgroundColor: const Color(0xffeaf2f9),
                                  foregroundColor: navy,
                                  child: Text(
                                    r.$1,
                                    style: const TextStyle(
                                      fontSize: 14,
                                      fontWeight: FontWeight.w700,
                                    ),
                                  ),
                                ),
                                title: Text(
                                  r.$2,
                                  style: const TextStyle(
                                    fontSize: 14,
                                    fontWeight: FontWeight.w700,
                                  ),
                                ),
                                subtitle: Text(
                                  'Compte •••• ${r.$3}',
                                  style: const TextStyle(
                                    color: muted,
                                    fontSize: 12,
                                  ),
                                ),
                                trailing: IconButton(
                                  tooltip: r.$4
                                      ? 'Retirer des favoris'
                                      : 'Ajouter aux favoris',
                                  icon: Icon(
                                    r.$4
                                        ? Icons.star_rounded
                                        : Icons.star_outline_rounded,
                                    color: r.$4
                                        ? const Color(0xffb57917)
                                        : muted,
                                  ),
                                  onPressed: () => setState(
                                    () => recipients[recipients.indexOf(r)] = (
                                      r.$1,
                                      r.$2,
                                      r.$3,
                                      !r.$4,
                                    ),
                                  ),
                                ),
                                onTap: () => open(
                                  context,
                                  TransferAmount(name: r.$2, last: r.$3),
                                ),
                              ),
                            ],
                          ],
                        ),
                        padding: const EdgeInsets.symmetric(vertical: 4),
                      ),
                  ],
                ),
              ),
              SizedBox(
                width: double.infinity,
                child: OutlinedButton.icon(
                  onPressed: addRecipient,
                  icon: const Icon(Icons.add),
                  label: const Text('Nouveau bénéficiaire'),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  /// Connected mode: the bank resolves the beneficiary from a mobile number;
  /// the demo recipients (no phone number) are not offered.
  Widget connectedTransfers() => Scaffold(
    backgroundColor: paper,
    appBar: AppBar(
      actions: const [beaHeaderLogo],
      centerTitle: true,
      title: const Text(
        'Virements',
        style: TextStyle(color: ink, fontSize: 16),
      ),
    ),
    body: SafeArea(
      child: Padding(
        padding: const EdgeInsets.all(22),
        child: Column(
          children: [
            Expanded(
              child: ListView(
                children: [
                  panel(
                    Column(
                      children: [
                        roundIcon(Icons.phone_iphone),
                        const SizedBox(height: 12),
                        heading('Virement vers un client BEA', size: 19),
                        const SizedBox(height: 8),
                        const Text(
                          'Saisissez son numéro de mobile. Son nom vous sera présenté par la banque avant toute confirmation.',
                          textAlign: TextAlign.center,
                          style: TextStyle(color: muted, fontSize: 13),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
            SizedBox(
              width: double.infinity,
              child: OutlinedButton.icon(
                onPressed: addPhoneRecipient,
                icon: const Icon(Icons.add),
                label: const Text('Nouveau bénéficiaire'),
              ),
            ),
          ],
        ),
      ),
    ),
  );

  Future<void> addPhoneRecipient() async {
    final phone = await showDialog<String>(
      context: context,
      builder: (_) => const _PhoneRecipientDialog(),
    );
    if (!mounted || phone == null) return;
    await open(context, TransferAmount.connected(phone: phone));
  }

  Future<void> addRecipient() async {
    final recipient = await showDialog<(String, String)>(
      context: context,
      builder: (_) => const RecipientDialog(),
    );
    if (!mounted || recipient == null) return;
    final (name, last) = recipient;
    setState(() {
      _DemoWalletScope.of(context).recipients.add((
        name.characters.first.toUpperCase(),
        name,
        last,
        false,
      ));
      favorites = false;
      search.clear();
    });
  }
}

class RecipientDialog extends StatefulWidget {
  const RecipientDialog({super.key});
  @override
  State<RecipientDialog> createState() => _RecipientDialogState();
}

class _RecipientDialogState extends State<RecipientDialog> {
  String name = '', rip = '';
  @override
  Widget build(BuildContext context) => AlertDialog(
    icon: const Center(child: BeaLogo(size: 36)),
    title: const Text('Nouveau bénéficiaire'),
    content: Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        TextField(
          decoration: const InputDecoration(labelText: 'Nom'),
          onChanged: (value) => setState(() => name = value.trim()),
        ),
        const SizedBox(height: 10),
        TextField(
          decoration: const InputDecoration(labelText: 'RIP de démonstration'),
          keyboardType: TextInputType.number,
          inputFormatters: [FilteringTextInputFormatter.digitsOnly],
          onChanged: (value) => setState(() => rip = value),
        ),
      ],
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Annuler'),
      ),
      TextButton(
        onPressed: name.isEmpty || rip.length < 4
            ? null
            : () =>
                  Navigator.pop(context, (name, rip.substring(rip.length - 4))),
        child: const Text('Ajouter'),
      ),
    ],
  );
}

class TransferAmount extends StatefulWidget {
  const TransferAmount({
    super.key,
    required this.name,
    required String this.last,
  }) : phone = null,
       qrPayload = null,
       transactionType = TransactionTypes.transfer;

  /// Connected mode: the server resolves the payee from [phone] (9 national
  /// digits) or a bank [qrPayload]; nothing entered here is shown as a name.
  const TransferAmount.connected({
    super.key,
    this.phone,
    this.qrPayload,
    this.transactionType = TransactionTypes.transfer,
  }) : name = '',
       last = null;
  final String name;
  final String? last, phone, qrPayload;
  final String transactionType;
  bool get connected => phone != null || qrPayload != null;
  @override
  State<TransferAmount> createState() => _TransferAmountState();
}

class _TransferAmountState extends State<TransferAmount> {
  String amount = '0';
  String note = '';
  bool creating = false;
  bool get merchant => widget.transactionType == TransactionTypes.qrPayment;

  Future<void> startIntent() async {
    final live = _Live.read(context);
    if (live == null || creating) return;
    setState(() => creating = true);
    await _payWithIntent(
      context,
      live,
      type: widget.transactionType,
      qrPayload: widget.qrPayload,
      recipientPhone: widget.phone == null ? null : '+213${widget.phone}',
      amount: '$amount.00',
      note: note.isEmpty ? null : note,
    );
    if (mounted) setState(() => creating = false);
  }

  Future<void> editNote() async {
    final value = await showDialog<String>(
      context: context,
      builder: (_) => _NoteDialog(initial: note),
    );
    if (mounted && value != null) setState(() => note = value.trim());
  }

  Widget header() {
    if (!widget.connected) {
      return ListTile(
        leading: CircleAvatar(
          child: Text(
            widget.name
                .split(RegExp(r'\s+'))
                .map((w) => w.characters.first)
                .take(2)
                .join(),
          ),
        ),
        title: Text(
          widget.name,
          style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
        ),
        subtitle: Text('Compte •••• ${widget.last}'),
        trailing: TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('Modifier'),
        ),
      );
    }
    return ListTile(
      leading: CircleAvatar(
        child: Icon(
          widget.phone != null ? Icons.phone_iphone : Icons.qr_code_2,
          size: 20,
        ),
      ),
      title: Text(
        widget.phone != null
            ? formatPhone(widget.phone!)
            : merchant
            ? 'QR marchand BEA'
            : 'QR client BEA',
        style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 14),
      ),
      // One line: ListTile intrinsic height ignores wrapped subtitles.
      subtitle: const Text(
        'Nom vérifié par la banque',
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
      ),
      trailing: TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Modifier'),
      ),
    );
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      actions: const [beaHeaderLogo],
      centerTitle: true,
      title: const Text('Montant', style: TextStyle(color: ink, fontSize: 16)),
    ),
    body: SafeArea(
      child: LayoutBuilder(
        builder: (context, box) => SingleChildScrollView(
          padding: const EdgeInsets.fromLTRB(24, 8, 24, 24),
          child: ConstrainedBox(
            constraints: BoxConstraints(minHeight: box.maxHeight - 32),
            child: IntrinsicHeight(
              child: Column(
                children: [
                  Container(
                    decoration: BoxDecoration(
                      color: paper,
                      borderRadius: BorderRadius.circular(16),
                    ),
                    child: header(),
                  ),
                  const Spacer(),
                  const SizedBox(height: 34),
                  Center(
                    child: BalanceReveal(
                      value: amount,
                      child: heading(
                        '${formatWholeAmount(amount)} DZD',
                        size: 40,
                      ),
                    ),
                  ),
                  const SizedBox(height: 8),
                  const _PrivateBalanceLine('Disponible'),
                  if (int.parse(amount) > availableBalance(context))
                    Semantics(
                      liveRegion: true,
                      child: const Padding(
                        padding: EdgeInsets.only(top: 8),
                        child: Text(
                          'Solde insuffisant. Diminuez le montant.',
                          style: TextStyle(
                            color: Color(0xffb63a3a),
                            fontSize: 13,
                          ),
                        ),
                      ),
                    ),
                  const SizedBox(height: 10),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      for (final preset in ['5000', '10000', '25000'])
                        TextButton(
                          onPressed: () => setState(() => amount = preset),
                          child: Text(formatWholeAmount(preset)),
                        ),
                    ],
                  ),
                  // The server accepts a note on transfers (API §12.3).
                  if (widget.connected && !merchant)
                    TextButton.icon(
                      onPressed: creating ? null : editNote,
                      icon: const Icon(Icons.edit_note, size: 18),
                      label: Text(
                        note.isEmpty ? 'Ajouter un motif' : 'Motif : $note',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                  const SizedBox(height: 18),
                  const Spacer(),
                  NumberPad(
                    onDigit: (digit) {
                      if (amount.length < 7) {
                        setState(
                          () => amount = amount == '0' ? digit : amount + digit,
                        );
                      }
                    },
                    onDelete: () => setState(
                      () => amount = amount.length == 1
                          ? '0'
                          : amount.substring(0, amount.length - 1),
                    ),
                  ),
                  FilledButton(
                    onPressed:
                        creating ||
                            int.parse(amount) == 0 ||
                            int.parse(amount) > availableBalance(context)
                        ? null
                        : widget.connected
                        ? startIntent
                        : () => open(
                            context,
                            DemoReview(
                              title: 'Confirmation',
                              last: widget.last,
                              recipient: widget.name,
                              amount: int.parse(amount),
                              icon: Icons.swap_horiz,
                            ),
                          ),
                    child: Text(
                      creating ? 'Vérification par la banque…' : 'Continuer',
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    ),
  );
}

String formatWholeAmount(String digits) =>
    digits.replaceAllMapped(RegExp(r'\B(?=(\d{3})+(?!\d))'), (_) => ' ');
