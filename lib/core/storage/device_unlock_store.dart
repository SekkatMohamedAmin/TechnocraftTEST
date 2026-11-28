import 'dart:convert';
import 'dart:math';

import 'package:cryptography/cryptography.dart';
import 'package:flutter/services.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:local_auth/local_auth.dart';

enum AppPinCheck { accepted, incorrect, locked }

/// Device-local convenience unlock. It does not authenticate to the bank API.
class DeviceUnlockStore {
  DeviceUnlockStore({
    FlutterSecureStorage? storage,
    LocalAuthentication? authentication,
    Random? random,
  }) : _storage = storage ?? const FlutterSecureStorage(),
       _authentication = authentication ?? LocalAuthentication(),
       _random = random ?? Random.secure();

  static const _pinKey = 'bea_device_unlock_pin_v1';
  static const _biometricsKey = 'bea_device_unlock_biometrics_v1';
  static const _failuresKey = 'bea_device_unlock_failures_v1';
  static const _lockUntilKey = 'bea_device_unlock_lock_until_v1';
  static const _pinLength = 6;
  static const _maxPinAttempts = 5;
  static const _lockDuration = Duration(seconds: 30);

  static final _kdf = Pbkdf2.hmacSha256(iterations: 100000, bits: 256);

  final FlutterSecureStorage _storage;
  final LocalAuthentication _authentication;
  final Random _random;

  Future<bool> get hasPin async => await _storage.read(key: _pinKey) != null;

  Future<bool> get biometricsEnabled async =>
      await _storage.read(key: _biometricsKey) == 'true';

  Future<bool> canUseBiometrics() async {
    try {
      if (!await _authentication.isDeviceSupported()) return false;
      return (await _authentication.getAvailableBiometrics()).isNotEmpty;
    } on LocalAuthException {
      return false;
    } on PlatformException {
      return false;
    }
  }

  Future<bool> authenticateBiometrics() async {
    try {
      return await _authentication.authenticate(
        localizedReason: 'Déverrouillez BEA Mobile',
        biometricOnly: true,
        persistAcrossBackgrounding: true,
      );
    } on LocalAuthException {
      return false;
    } on PlatformException {
      return false;
    }
  }

  Future<void> enableBiometrics() =>
      _storage.write(key: _biometricsKey, value: 'true');

  Future<void> savePin(String pin) async {
    if (pin.length != _pinLength || !RegExp(r'^\d{6}$').hasMatch(pin)) {
      throw ArgumentError.value(pin, 'pin', 'A six-digit code is required.');
    }
    if (pin.split('').toSet().length == 1 ||
        pin == '012345' ||
        pin == '123456' ||
        pin == '654321' ||
        pin == '543210') {
      throw ArgumentError.value(pin, 'pin', 'Choose a less predictable code.');
    }

    final salt = List<int>.generate(16, (_) => _random.nextInt(256));
    final hash = await _hashPin(pin, salt);
    await _storage.write(
      key: _pinKey,
      value: jsonEncode({
        'salt': base64Encode(salt),
        'hash': base64Encode(hash),
      }),
    );
    await _clearFailures();
  }

  Future<AppPinCheck> verifyPin(String pin) async {
    final until = int.tryParse(await _storage.read(key: _lockUntilKey) ?? '');
    if (until != null && DateTime.now().millisecondsSinceEpoch < until) {
      return AppPinCheck.locked;
    }
    if (until != null) await _storage.delete(key: _lockUntilKey);

    final raw = await _storage.read(key: _pinKey);
    if (raw == null) return AppPinCheck.incorrect;

    List<int> salt;
    List<int> expected;
    try {
      final decoded = jsonDecode(raw);
      if (decoded is! Map<String, dynamic> ||
          decoded['salt'] is! String ||
          decoded['hash'] is! String) {
        return AppPinCheck.incorrect;
      }
      salt = base64Decode(decoded['salt'] as String);
      expected = base64Decode(decoded['hash'] as String);
    } on FormatException {
      return AppPinCheck.incorrect;
    }

    final actual = await _hashPin(pin, salt);
    if (_constantTimeEquals(actual, expected)) {
      await _clearFailures();
      return AppPinCheck.accepted;
    }

    final failures =
        (int.tryParse(await _storage.read(key: _failuresKey) ?? '') ?? 0) + 1;
    if (failures >= _maxPinAttempts) {
      final nextUnlock = DateTime.now()
          .add(_lockDuration)
          .millisecondsSinceEpoch;
      await _storage.write(key: _lockUntilKey, value: '$nextUnlock');
      await _storage.delete(key: _failuresKey);
      return AppPinCheck.locked;
    }
    await _storage.write(key: _failuresKey, value: '$failures');
    return AppPinCheck.incorrect;
  }

  Future<void> clearPinFailures() => _clearFailures();

  Future<List<int>> _hashPin(String pin, List<int> salt) async =>
      (await _kdf.deriveKeyFromPassword(
        password: pin,
        nonce: salt,
      )).extractBytes();

  Future<void> _clearFailures() async {
    await _storage.delete(key: _failuresKey);
    await _storage.delete(key: _lockUntilKey);
  }

  bool _constantTimeEquals(List<int> a, List<int> b) {
    if (a.length != b.length) return false;
    var difference = 0;
    for (var i = 0; i < a.length; i++) {
      difference |= a[i] ^ b[i];
    }
    return difference == 0;
  }
}
