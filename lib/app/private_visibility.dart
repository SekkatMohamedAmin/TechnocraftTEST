import 'dart:async';

import 'package:flutter/material.dart';

import '../core/storage/device_unlock_store.dart';

/// Keeps financial values hidden until the user confirms with device
/// biometrics or their BEA app PIN.
mixin PrivateVisibility<T extends StatefulWidget> on State<T> {
  bool privateValuesVisible = false;
  bool _unlockInProgress = false;
  final DeviceUnlockStore _deviceUnlock = DeviceUnlockStore();
  late final AppLifecycleListener _lifecycle;

  @override
  void initState() {
    super.initState();
    _lifecycle = AppLifecycleListener(
      onInactive: hidePrivateValues,
      onHide: hidePrivateValues,
    );
  }

  void hidePrivateValues() {
    if (privateValuesVisible) setState(() => privateValuesVisible = false);
  }

  Future<void> togglePrivateValues() async {
    if (privateValuesVisible) {
      hidePrivateValues();
      return;
    }
    if (_unlockInProgress) return;

    _unlockInProgress = true;
    try {
      final accepted = await showDialog<bool>(
        context: context,
        barrierDismissible: false,
        builder: (_) => _PrivateUnlockDialog(store: _deviceUnlock),
      );
      if (mounted && accepted == true) {
        setState(() => privateValuesVisible = true);
      }
    } catch (_) {
      // Keep private values hidden if the platform prompt cannot open.
    } finally {
      _unlockInProgress = false;
    }
  }

  @override
  void dispose() {
    _lifecycle.dispose();
    super.dispose();
  }
}

class _PrivateUnlockDialog extends StatefulWidget {
  const _PrivateUnlockDialog({required this.store});
  final DeviceUnlockStore store;

  @override
  State<_PrivateUnlockDialog> createState() => _PrivateUnlockDialogState();
}

class _PrivateUnlockDialogState extends State<_PrivateUnlockDialog> {
  bool _loading = true;
  bool _checking = false;
  bool _hasPin = false;
  bool _biometricsAvailable = false;
  String _pin = '';
  String? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) unawaited(_prepare());
    });
  }

  Future<void> _prepare() async {
    try {
      final hasPin = await widget.store.hasPin;
      final biometricsAvailable = await widget.store.canUseBiometrics();
      if (!mounted) return;
      setState(() {
        _hasPin = hasPin;
        _biometricsAvailable = biometricsAvailable;
        _loading = false;
      });
      if (biometricsAvailable) await _authenticateBiometrics();
    } catch (_) {
      if (mounted) {
        setState(() {
          _loading = false;
          _error = 'Le déverrouillage sécurisé est indisponible.';
        });
      }
    }
  }

  Future<void> _authenticateBiometrics() async {
    if (_checking || !_biometricsAvailable) return;
    setState(() {
      _checking = true;
      _error = null;
    });
    var accepted = false;
    try {
      accepted = await widget.store.authenticateBiometrics();
      if (accepted) await widget.store.clearPinFailures();
    } catch (_) {
      accepted = false;
    }
    if (!mounted) return;
    if (accepted) {
      Navigator.pop(context, true);
    } else {
      setState(() {
        _checking = false;
        _error = _hasPin
            ? 'Biométrie non confirmée. Saisissez votre code PIN BEA.'
            : 'Biométrie non confirmée et aucun code PIN BEA configuré.';
      });
    }
  }

  void _addDigit(String digit) {
    if (_checking || !_hasPin || _pin.length >= 6) return;
    final next = _pin + digit;
    setState(() {
      _pin = next;
      _error = null;
    });
    if (next.length == 6) unawaited(_verifyPin(next));
  }

  Future<void> _verifyPin(String pin) async {
    if (_checking) return;
    setState(() => _checking = true);
    try {
      final result = await widget.store.verifyPin(pin);
      if (!mounted) return;
      if (result == AppPinCheck.accepted) {
        Navigator.pop(context, true);
        return;
      }
      setState(() {
        _pin = '';
        _checking = false;
        _error = result == AppPinCheck.locked
            ? 'Trop de tentatives. Attendez 30 secondes${_biometricsAvailable ? ' ou utilisez la biométrie.' : '.'}'
            : 'Code PIN incorrect. Réessayez.';
      });
    } catch (_) {
      if (mounted) {
        setState(() {
          _pin = '';
          _checking = false;
          _error = 'Impossible de vérifier le code PIN.';
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Confirmez avec votre passkey'),
    content: SizedBox(
      width: 320,
      child: _loading
          ? const Padding(
              padding: EdgeInsets.symmetric(vertical: 28),
              child: Center(child: CircularProgressIndicator()),
            )
          : Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Text(
                  'Utilisez Face ID, votre empreinte ou le code PIN BEA.',
                  textAlign: TextAlign.center,
                ),
                const SizedBox(height: 16),
                Semantics(
                  label: '${_pin.length} chiffres saisis sur 6',
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      for (var index = 0; index < 6; index++)
                        Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 7),
                          child: Icon(
                            index < _pin.length
                                ? Icons.circle
                                : Icons.circle_outlined,
                            size: 13,
                            color: const Color(0xff063b70),
                          ),
                        ),
                    ],
                  ),
                ),
                const SizedBox(height: 10),
                if (_hasPin)
                  GridView.count(
                    crossAxisCount: 3,
                    shrinkWrap: true,
                    physics: const NeverScrollableScrollPhysics(),
                    childAspectRatio: 1.55,
                    children: [
                      for (final digit in const [
                        '1',
                        '2',
                        '3',
                        '4',
                        '5',
                        '6',
                        '7',
                        '8',
                        '9',
                        '',
                        '0',
                        'delete',
                      ])
                        if (digit.isEmpty)
                          const SizedBox.shrink()
                        else if (digit == 'delete')
                          IconButton(
                            onPressed: _checking || _pin.isEmpty
                                ? null
                                : () => setState(
                                    () => _pin = _pin.substring(
                                      0,
                                      _pin.length - 1,
                                    ),
                                  ),
                            tooltip: 'Effacer un chiffre',
                            icon: const Icon(Icons.backspace_outlined),
                          )
                        else
                          TextButton(
                            onPressed: _checking
                                ? null
                                : () => _addDigit(digit),
                            child: Text(
                              digit,
                              style: const TextStyle(
                                fontSize: 21,
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                          ),
                    ],
                  )
                else
                  const Padding(
                    padding: EdgeInsets.symmetric(vertical: 20),
                    child: Text(
                      'Aucun code PIN BEA n’est configuré sur cet appareil.',
                      textAlign: TextAlign.center,
                      style: TextStyle(color: const Color(0xff6b7c8e)),
                    ),
                  ),
                if (_checking) const LinearProgressIndicator(),
                if (_error != null) ...[
                  const SizedBox(height: 8),
                  Text(
                    _error!,
                    textAlign: TextAlign.center,
                    style: const TextStyle(color: Color(0xffa73539)),
                  ),
                ],
                if (_biometricsAvailable && !_checking)
                  TextButton.icon(
                    onPressed: _authenticateBiometrics,
                    icon: const Icon(Icons.fingerprint),
                    label: const Text('Réessayer la biométrie'),
                  ),
              ],
            ),
    ),
    actions: [
      TextButton(
        onPressed: _checking ? null : () => Navigator.pop(context, false),
        child: const Text('Annuler'),
      ),
    ],
  );
}
