part of 'main.dart';

// Product names and annual fees from https://bea.dz/mastercard (November 2026).
enum _Product {
  prepaid('Prépayée', '1 500', Color(0xff23746b)),
  classic('Classique', '3 000', Color(0xff175a96)),
  platinum('Platinum', '10 000', Color(0xff637683)),
  elite('World Elite', '20 000', Color(0xff262b39)),
  business('Business', '12 000', Color(0xff755230)),
  worldBusiness('World Business', '17 000', Color(0xff47496e));

  const _Product(this.label, this.fee, this.tint);
  final String label, fee;
  final Color tint;

  bool get corporate => this == business || this == worldBusiness;
}

class _CardSection extends StatefulWidget {
  const _CardSection({
    required this.storagePrefix,
    required this.visibleBalance,
    required this.demoLimit,
  });
  final String storagePrefix;
  final bool visibleBalance, demoLimit;

  @override
  State<_CardSection> createState() => _CardSectionState();
}

class _CardSectionState extends State<_CardSection>
    with PrivateVisibility<_CardSection> {
  static const storage = FlutterSecureStorage();
  bool loading = true, failed = false, saving = false;
  bool locked = false, online = true, contactless = true;
  _Product? draft;

  @override
  void initState() {
    super.initState();
    restore();
  }

  String key(String field) => '${widget.storagePrefix}_$field';

  Future<void> restore() async {
    setState(() {
      loading = true;
      failed = false;
    });
    try {
      final values = await Future.wait([
        for (final field in ['lock', 'online', 'contactless', 'draft'])
          storage.read(key: key(field)),
      ]);
      if (!mounted) return;
      setState(() {
        locked = values[0] == 'true';
        online = values[1] != 'false';
        contactless = values[2] != 'false';
        draft = _Product.values.where((p) => p.name == values[3]).firstOrNull;
      });
    } catch (_) {
      if (mounted) setState(() => failed = true);
    } finally {
      if (mounted) setState(() => loading = false);
    }
  }

  Future<void> save(String field, String value, VoidCallback apply) async {
    if (saving) return;
    setState(() => saving = true);
    try {
      await storage.write(key: key(field), value: value);
      if (mounted) setState(apply);
    } catch (_) {
      if (mounted) {
        message(
          context,
          'Enregistrement impossible sur cet appareil. Réessayez.',
        );
      }
    } finally {
      if (mounted) setState(() => saving = false);
    }
  }

  Future<void> changeLock(bool block) async {
    final confirmed = await bankPrompt(
      context,
      title: block ? 'Bloquer cette carte ?' : 'Débloquer cette carte ?',
      body: block
          ? 'Les paiements de la Mastercard de démonstration •••• 1234 seront désactivés. Vous pourrez la débloquer ici à tout moment.'
          : 'La Mastercard de démonstration •••• 1234 retrouvera ses réglages de paiement précédents.',
      action: block ? 'Bloquer la carte' : 'Débloquer la carte',
      icon: block ? Icons.lock_outline : Icons.lock_open_outlined,
      caution: block,
    );
    if (!mounted || !confirmed) return;
    await save('lock', block.toString(), () {
      locked = block;
      privateValuesVisible = false;
    });
  }

  Future<void> request() async {
    final product = await open<_Product>(
      context,
      _CardCatalogue(current: draft),
    );
    if (product == null || !mounted) return;
    await save('draft', product.name, () => draft = product);
  }

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      heading('Mes cartes', size: 21),
      const SizedBox(height: 12),
      if (loading)
        const Center(child: CircularProgressIndicator())
      else if (failed)
        panel(
          Column(
            children: [
              caption(
                'Les réglages de carte sont indisponibles sur cet appareil.',
              ),
              TextButton(onPressed: restore, child: const Text('Réessayer')),
            ],
          ),
        )
      else ...[
        Row(
          children: [
            const Expanded(
              child: Text(
                'Mastercard Platinum',
                style: TextStyle(fontWeight: FontWeight.w700),
              ),
            ),
            DecoratedBox(
              decoration: BoxDecoration(
                color: locked
                    ? const Color(0xfff9ebe6)
                    : const Color(0xffe4f4ed),
                borderRadius: BorderRadius.circular(20),
              ),
              child: Padding(
                padding: const EdgeInsets.symmetric(
                  horizontal: 11,
                  vertical: 6,
                ),
                child: Text(
                  locked ? 'Carte bloquée' : 'Active',
                  style: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w700,
                    color: locked
                        ? const Color(0xff873e2d)
                        : const Color(0xff176447),
                  ),
                ),
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),
        PlatinumCard(showDetails: !locked && privateValuesVisible),
        Wrap(
          alignment: WrapAlignment.spaceBetween,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            const Text(
              'Touchez pour retourner',
              style: TextStyle(fontSize: 12, color: muted),
            ),
            TextButton.icon(
              onPressed: locked ? null : togglePrivateValues,
              icon: Icon(
                privateValuesVisible
                    ? Icons.visibility_off_outlined
                    : Icons.visibility_outlined,
                size: 17,
              ),
              label: Text(
                privateValuesVisible
                    ? 'Masquer les détails'
                    : 'Afficher les détails',
              ),
            ),
          ],
        ),
        panel(
          Column(
            children: [
              if (widget.demoLimit) ...[
                detailRow(
                  'Plafond mensuel',
                  widget.visibleBalance
                      ? '86 400,00 / 300 000,00 DZD'
                      : '•••••••• DZD',
                ),
                if (widget.visibleBalance)
                  const LinearProgressIndicator(
                    value: .288,
                    color: teal,
                    backgroundColor: paper,
                  ),
              ],
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: const Text('Paiements en ligne'),
                value: !locked && online,
                onChanged: locked || saving
                    ? null
                    : (v) => save('online', v.toString(), () => online = v),
              ),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: const Text('Sans contact'),
                value: !locked && contactless,
                onChanged: locked || saving
                    ? null
                    : (v) => save(
                        'contactless',
                        v.toString(),
                        () => contactless = v,
                      ),
              ),
              const Divider(height: 1),
              SwitchListTile(
                contentPadding: EdgeInsets.zero,
                title: const Text('Blocage temporaire'),
                subtitle: const Text('Carte de démonstration'),
                value: locked,
                onChanged: saving ? null : changeLock,
              ),
            ],
          ),
        ),
        const SizedBox(height: 18),
        if (draft != null)
          panel(
            Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    roundIcon(
                      Icons.assignment_turned_in_outlined,
                      color: green,
                    ),
                    const SizedBox(width: 12),
                    Expanded(child: heading('Demande préparée', size: 17)),
                  ],
                ),
                const SizedBox(height: 10),
                Text(
                  'Mastercard ${draft!.label}',
                  style: const TextStyle(fontWeight: FontWeight.w700),
                ),
                caption(
                  'Choix enregistré sur cet appareil. Déposez votre dossier en agence BEA pour finaliser votre demande.',
                ),
              ],
            ),
          ),
        const SizedBox(height: 10),
        OutlinedButton.icon(
          onPressed: saving ? null : request,
          icon: Icon(
            draft == null ? Icons.add_card : Icons.assignment_outlined,
          ),
          label: Text(
            draft == null ? 'Demander une carte' : 'Consulter ma demande',
          ),
        ),
      ],
    ],
  );
}

class _CardCatalogue extends StatefulWidget {
  const _CardCatalogue({this.current});
  final _Product? current;

  @override
  State<_CardCatalogue> createState() => _CardCatalogueState();
}

class _CardCatalogueState extends State<_CardCatalogue> {
  late _Product? selected = widget.current;
  late bool corporate = selected?.corporate ?? false;

  Future<void> confirm() async {
    final product = selected!;
    final accepted = await bankPrompt(
      context,
      title: 'Préparer votre demande ?',
      body:
          'Mastercard ${product.label} · ${product.fee} DA par an. Votre choix sera enregistré sur cet appareil. La souscription se fait ensuite en agence, avec votre dossier.',
      action: 'Enregistrer ma demande',
      icon: Icons.add_card,
    );
    if (mounted && accepted) Navigator.pop(context, product);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: paper,
    appBar: AppBar(
      title: const Text('Demande de carte', style: TextStyle(fontSize: 18)),
      centerTitle: true,
      actions: const [beaHeaderLogo],
    ),
    body: ListView(
      padding: const EdgeInsets.fromLTRB(20, 24, 20, 24),
      children: [
        heading('Choisissez votre Mastercard'),
        const SizedBox(height: 8),
        caption('Préparez votre demande avant votre passage en agence.'),
        const SizedBox(height: 20),
        SegmentedButton<bool>(
          segments: const [
            ButtonSegment(value: false, label: Text('Particuliers')),
            ButtonSegment(value: true, label: Text('Entreprises')),
          ],
          selected: {corporate},
          showSelectedIcon: false,
          onSelectionChanged: (values) => setState(() {
            corporate = values.single;
            selected = widget.current?.corporate == corporate
                ? widget.current
                : null;
          }),
        ),
        const SizedBox(height: 16),
        for (final product in _Product.values.where(
          (p) => p.corporate == corporate,
        ))
          Padding(
            padding: const EdgeInsets.only(bottom: 10),
            child: Semantics(
              selected: selected == product,
              button: true,
              child: Material(
                color: selected == product
                    ? const Color(0xffedf5fb)
                    : Colors.white,
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(16),
                  side: BorderSide(
                    color: selected == product ? navy : const Color(0xffdce4ec),
                  ),
                ),
                child: InkWell(
                  borderRadius: BorderRadius.circular(16),
                  onTap: () => setState(() => selected = product),
                  child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Row(
                      children: [
                        ExcludeSemantics(
                          child: Container(
                            width: 66,
                            height: 43,
                            decoration: BoxDecoration(
                              borderRadius: BorderRadius.circular(6),
                              gradient: LinearGradient(
                                colors: [
                                  Color.lerp(product.tint, Colors.white, .22)!,
                                  product.tint,
                                  Color.lerp(product.tint, Colors.black, .26)!,
                                ],
                              ),
                            ),
                            child: Stack(
                              children: [
                                Positioned.fill(
                                  child: Opacity(
                                    opacity: .26,
                                    child: SvgPicture.asset(
                                      'assets/card-world.svg',
                                      fit: BoxFit.cover,
                                    ),
                                  ),
                                ),
                                Positioned(
                                  right: 5,
                                  bottom: 4,
                                  child: SvgPicture.asset(
                                    'assets/mastercard-mark.svg',
                                    width: 17,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ),
                        const SizedBox(width: 14),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                product.label,
                                style: const TextStyle(
                                  fontSize: 16,
                                  fontWeight: FontWeight.w700,
                                  color: ink,
                                ),
                              ),
                              Text(
                                '${product.fee} DA / an',
                                style: const TextStyle(
                                  color: muted,
                                  fontSize: 13,
                                ),
                              ),
                            ],
                          ),
                        ),
                        Icon(
                          selected == product
                              ? Icons.check_circle
                              : Icons.radio_button_unchecked,
                          size: 21,
                          color: selected == product
                              ? navy
                              : const Color(0xff97a7b5),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
          ),
        const SizedBox(height: 8),
        panel(
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  const Icon(
                    Icons.account_balance_outlined,
                    size: 20,
                    color: navy,
                  ),
                  const SizedBox(width: 10),
                  Expanded(child: heading('À prévoir en agence', size: 16)),
                ],
              ),
              const SizedBox(height: 8),
              caption(
                'Un compte en dinars et un compte en euros sont requis. Votre agence BEA vous indiquera les justificatifs adaptés à votre situation.',
              ),
            ],
          ),
        ),
      ],
    ),
    bottomNavigationBar: SafeArea(
      top: false,
      minimum: const EdgeInsets.fromLTRB(20, 8, 20, 12),
      child: FilledButton(
        onPressed: selected == null
            ? null
            : selected == widget.current
            ? () => Navigator.pop(context)
            : confirm,
        child: Text(
          selected != null && selected == widget.current
              ? 'Terminer'
              : 'Préparer la demande',
        ),
      ),
    ),
  );
}
