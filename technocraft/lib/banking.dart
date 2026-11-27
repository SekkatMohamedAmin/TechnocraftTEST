part of 'main.dart';

const transactions = [
  Operation(
    'Transfert à Amine B.',
    'Virement émis',
    '15:30',
    'Aujourd’hui',
    '5 000,00',
    Icons.north_east,
  ),
  Operation(
    'Salaire',
    'Virement reçu',
    '09:20',
    'Aujourd’hui',
    '75 000,00',
    Icons.south_west,
    incoming: true,
  ),
  Operation(
    'Paiement Marchand',
    'Café Le Milk Bar',
    '18:45',
    'Hier',
    '2 200,00',
    Icons.shopping_cart_outlined,
  ),
  Operation(
    'Sonelgaz',
    'Facture électricité',
    '11:02',
    'Hier',
    '4 380,00',
    Icons.bolt_outlined,
  ),
  Operation(
    'Retrait DAB',
    'BEA Agence Didouche Mourad',
    '19:12',
    '24 novembre',
    '20 000,00',
    Icons.payments_outlined,
  ),
  Operation(
    'Virement de Yasmine K.',
    'Virement reçu',
    '08:40',
    '24 novembre',
    '12 500,00',
    Icons.south_west,
    incoming: true,
  ),
  Operation(
    'Djezzy',
    'Recharge mobile',
    '13:27',
    '22 novembre',
    '1 000,00',
    Icons.phone_android,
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
    this.incoming = false,
  });
  final String name, detail, time, day, amount;
  final IconData icon;
  final bool incoming;
  String get total => '${incoming ? '+' : '−'} $amount DZD';
}

class Banking extends StatefulWidget {
  const Banking({super.key, this.initialTab = 0});
  final int initialTab;
  @override
  State<Banking> createState() => _BankingState();
}

class _BankingState extends State<Banking> {
  static const accounts = [
    'Compte Courant',
    'Compte Épargne',
    'Compte Devises',
  ];
  static const amounts = ['1 248 750,00', '3 520 000,00', '2 450,00'];
  static const endings = ['67 89', '04 12', '15 47'];
  late int tab = widget.initialTab;
  int account = 0, filter = 0;
  bool showBalance = true, online = true, contactless = true, locked = false;
  bool biometric = true, alerts = true;
  final unread = {0, 1};
  String search = '';
  DateTimeRange? period;

  void select(int value) {
    if (value == 2) {
      open(context, const QrPayment());
      return;
    }
    setState(() => tab = value);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: paper,
    appBar: AppBar(
      titleSpacing: 24,
      actionsPadding: const EdgeInsets.only(right: 20),
      title: tab == 0
          ? Image.asset(
              'assets/bea-mark.png',
              width: 88,
              height: 34,
              alignment: Alignment.centerLeft,
            )
          : Text(
              tab == 1
                  ? 'Mes comptes'
                  : tab == 3
                  ? 'Historique'
                  : 'Mon profil',
            ),
      actions: [
        if (tab == 0) ...[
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
    body: ListView(
      key: PageStorageKey(tab),
      padding: const EdgeInsets.fromLTRB(24, 14, 24, 32),
      children: switch (tab) {
        0 => dashboard(),
        1 => accountPage(),
        3 => history(),
        _ => profile(),
      },
    ),
    bottomNavigationBar: Material(
      color: Colors.white,
      elevation: 12,
      child: SafeArea(
        top: false,
        child: Row(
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
                          child: Container(
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              border: Border.all(color: Colors.white, width: 5),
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
                      )
                    : InkWell(
                        onTap: () => select(i),
                        child: Padding(
                          padding: const EdgeInsets.symmetric(vertical: 10),
                          child: Column(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              i == 1
                                  ? assetIcon(
                                      'accounts',
                                      size: 22,
                                      color: tab == i ? navy : muted,
                                    )
                                  : bankingIcon(
                                      icon,
                                      size: 22,
                                      color: tab == i ? navy : muted,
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
      ),
    ),
  );

  List<Widget> dashboard() => [
    heading('Bonjour, Ahmed'),
    const SizedBox(height: 6),
    caption('Bienvenue sur BEA Mobile'),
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
              'assets/emblem-white.png',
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
                      for (var i = 0; i < accounts.length; i++)
                        PopupMenuItem(value: i, child: Text(accounts[i])),
                    ],
                    child: Row(
                      children: [
                        Text(
                          accounts[account],
                          style: const TextStyle(color: Colors.white),
                        ),
                        assetIcon('expand', size: 16, color: Colors.white70),
                      ],
                    ),
                  ),
                  IconButton(
                    onPressed: () => setState(() => showBalance = !showBalance),
                    tooltip: showBalance
                        ? 'Masquer le solde'
                        : 'Afficher le solde',
                    icon: assetIcon(
                      showBalance ? 'eye' : 'hidden',
                      size: 19,
                      color: Colors.white70,
                    ),
                  ),
                ],
              ),
              if (showBalance)
                FittedBox(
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
                        TextSpan(text: amounts[account].split(',').first),
                        const TextSpan(
                          text: ',00',
                          style: TextStyle(fontSize: 22, color: Colors.white70),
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
    operationList(transactions.take(4)),
    const SizedBox(height: 16),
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
  );

  Widget operationList(
    Iterable<Operation> operations, {
    bool details = false,
  }) => panel(
    Column(
      children: [
        for (final item in operations)
          ListTile(
            contentPadding: const EdgeInsets.symmetric(horizontal: 12),
            minLeadingWidth: 30,
            horizontalTitleGap: 10,
            leading: roundIcon(item.icon, color: item.incoming ? green : navy),
            title: Text(
              item.name,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700),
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
            onTap: () => showReceipt(context, item),
          ),
      ],
    ),
    padding: const EdgeInsets.symmetric(vertical: 5),
  );

  List<Widget> accountPage() => [
    panel(
      Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          eyebrow('AVOIRS TOTAUX'),
          const SizedBox(height: 10),
          heading('4 768 750,00 DZD'),
          const SizedBox(height: 17),
          const LinearProgressIndicator(
            value: .26,
            color: navy,
            backgroundColor: teal,
            borderRadius: BorderRadius.all(Radius.circular(10)),
          ),
          const SizedBox(height: 9),
          caption('● Courant · 26 %     ● Épargne · 74 %'),
        ],
      ),
    ),
    const SizedBox(height: 15),
    panel(
      Column(
        children: [
          for (var i = 0; i < accounts.length; i++)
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
                  Flexible(child: Text('RIB •••• ${endings[i]}')),
                  IconButton(
                    visualDensity: VisualDensity.compact,
                    tooltip: 'Copier le RIB de démonstration',
                    icon: const Icon(Icons.copy, size: 15),
                    onPressed: () {
                      Clipboard.setData(
                        ClipboardData(text: 'RIB •••• ${endings[i]}'),
                      );
                      message(context, 'RIB de démonstration copié');
                    },
                  ),
                ],
              ),
              trailing: Text(
                '${amounts[i]}\n${i == 2 ? 'EUR' : 'DZD'}',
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
    Row(
      mainAxisAlignment: MainAxisAlignment.spaceBetween,
      children: [heading('Ma carte', size: 20), caption('CIB Platinum')],
    ),
    const SizedBox(height: 13),
    const PlatinumCard(),
    const SizedBox(height: 22),
    panel(
      Column(
        children: [
          const ListTile(
            title: Text('Plafond mensuel'),
            subtitle: Text('86 400,00 / 300 000,00 DZD'),
          ),
          setting(
            'Paiements en ligne',
            'E-paiement CIB',
            online,
            (v) => setState(() => online = v),
          ),
          setting(
            'Sans contact',
            'Paiements TPE',
            contactless,
            (v) => setState(() => contactless = v),
          ),
          setting(
            'Bloquer temporairement',
            'Réactivable à tout moment',
            locked,
            (v) => setState(() => locked = v),
          ),
        ],
      ),
    ),
  ];

  Future<void> choosePeriod() async {
    final range = await showDateRangePicker(
      context: context,
      firstDate: DateTime(2025, 11, 1),
      lastDate: DateTime(2025, 11, 30),
      initialDateRange: period,
    );
    if (mounted && range != null) setState(() => period = range);
  }

  List<Widget> history() {
    final visible = transactions.where((t) {
      final day = {
        'Aujourd’hui': 27,
        'Hier': 26,
        '24 novembre': 24,
        '22 novembre': 22,
      }[t.day]!;
      final date = DateTime(2025, 11, day);
      return (period == null ||
              (!date.isBefore(period!.start) && !date.isAfter(period!.end))) &&
          (filter == 0 || t.incoming == (filter == 1)) &&
          '${t.name} ${t.detail}'.toLowerCase().contains(
            search.trim().toLowerCase(),
          );
    }).toList();
    return [
      TextFormField(
        initialValue: search,
        onChanged: (value) => setState(() => search = value),
        decoration: const InputDecoration(
          prefixIcon: Icon(Icons.search),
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
              label: const Text('Période'),
              onDeleted: () => setState(() => period = null),
            ),
        ],
      ),
      const SizedBox(height: 9),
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
          Expanded(child: panel(const Text('Sorties · nov.\n− 32 580,00'))),
        ],
      ),
      if (visible.isEmpty)
        const Padding(
          padding: EdgeInsets.all(22),
          child: Center(child: Text('Aucune opération')),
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
          setting(
            'Connexion biométrique',
            'Face ID et empreinte digitale',
            biometric,
            (value) => setState(() => biometric = value),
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
      onPressed: () => Navigator.of(context).pushAndRemoveUntil(
        MaterialPageRoute(builder: (_) => const Intro()),
        (_) => false,
      ),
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
  final recipients = [
    ('AB', 'Amine Bouzid', '5678', true),
    ('FB', 'Maman', '4321', true),
    ('YK', 'Yasmine K.', '2814', false),
  ];
  bool favorites = true;
  String search = '';

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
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
              onChanged: (value) => setState(() => search = value),
              decoration: const InputDecoration(
                prefixIcon: Icon(Icons.search),
                hintText: 'Rechercher un bénéficiaire…',
              ),
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                for (final (label, value) in const [
                  ('Favoris', true),
                  ('Tous', false),
                ])
                  Expanded(
                    child: TextButton(
                      onPressed: () => setState(() => favorites = value),
                      child: Text(
                        label,
                        style: TextStyle(
                          fontWeight: favorites == value
                              ? FontWeight.w800
                              : FontWeight.w500,
                        ),
                      ),
                    ),
                  ),
              ],
            ),
            const Divider(),
            Expanded(
              child: ListView(
                children: [
                  for (final (initials, name, last, favorite) in recipients)
                    if ((!favorites || favorite) &&
                        name.toLowerCase().contains(
                          search.trim().toLowerCase(),
                        ))
                      ListTile(
                        contentPadding: EdgeInsets.zero,
                        leading: CircleAvatar(child: Text(initials)),
                        title: Text(name),
                        subtitle: Text('Compte •••• $last'),
                        trailing: favorite
                            ? const Icon(Icons.star, color: Color(0xffd9aa4e))
                            : null,
                        onTap: () => open(
                          context,
                          TransferAmount(name: name, last: last),
                        ),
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

  Future<void> addRecipient() async {
    final recipient = await showDialog<(String, String)>(
      context: context,
      builder: (_) => const RecipientDialog(),
    );
    if (!mounted || recipient == null) return;
    final (name, last) = recipient;
    setState(() {
      recipients.add((name.characters.first.toUpperCase(), name, last, false));
      favorites = false;
      search = '';
    });
  }
}

class RecipientDialog extends StatefulWidget {
  const RecipientDialog({super.key});
  @override
  State<RecipientDialog> createState() => _RecipientDialogState();
}

class _RecipientDialogState extends State<RecipientDialog> {
  String name = '', rib = '';
  @override
  Widget build(BuildContext context) => AlertDialog(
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
          decoration: const InputDecoration(labelText: 'RIB de démonstration'),
          keyboardType: TextInputType.number,
          inputFormatters: [FilteringTextInputFormatter.digitsOnly],
          onChanged: (value) => setState(() => rib = value),
        ),
      ],
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Annuler'),
      ),
      TextButton(
        onPressed: name.isEmpty || rib.length < 4
            ? null
            : () =>
                  Navigator.pop(context, (name, rib.substring(rib.length - 4))),
        child: const Text('Ajouter'),
      ),
    ],
  );
}

class TransferAmount extends StatefulWidget {
  const TransferAmount({super.key, required this.name, required this.last});
  final String name, last;
  @override
  State<TransferAmount> createState() => _TransferAmountState();
}

class _TransferAmountState extends State<TransferAmount> {
  String amount = '0';
  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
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
                    child: ListTile(
                      leading: CircleAvatar(
                        child: Text(
                          widget.name
                              .split(' ')
                              .map((w) => w.characters.first)
                              .take(2)
                              .join(),
                        ),
                      ),
                      title: Text(
                        widget.name,
                        style: const TextStyle(
                          fontWeight: FontWeight.w700,
                          fontSize: 14,
                        ),
                      ),
                      subtitle: Text('Compte •••• ${widget.last}'),
                      trailing: TextButton(
                        onPressed: () => Navigator.pop(context),
                        child: const Text('Modifier'),
                      ),
                    ),
                  ),
                  const Spacer(),
                  const SizedBox(height: 34),
                  Center(
                    child: heading(
                      '${formatWholeAmount(amount)} DZD',
                      size: 40,
                    ),
                  ),
                  const SizedBox(height: 8),
                  Center(child: caption('Disponible · 1 248 750,00 DZD')),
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
                        int.parse(amount) == 0 || int.parse(amount) > 1248750
                        ? null
                        : () => open(
                            context,
                            DemoReview(
                              title: 'Confirmation',
                              last: widget.last,
                              recipient: widget.name,
                              amount: '${formatWholeAmount(amount)},00 DZD',
                              icon: Icons.swap_horiz,
                            ),
                          ),
                    child: const Text('Continuer'),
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
