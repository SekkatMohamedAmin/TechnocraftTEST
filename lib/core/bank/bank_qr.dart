import 'dart:convert';

import 'bank_backend.dart';

/// Routing hint read from a bank QR (`BEAQR1.<base64url JSON>.<signature>`,
/// API §12.2).
///
/// The signature is NOT checked here: the app only uses `t` to pick the
/// operation type and `a` to know whether to ask for an amount. The server
/// re-verifies the whole code when the intent is created.
class BankQrHint {
  const BankQrHint({required this.transactionType, this.amount});

  /// [TransactionTypes.qrPayment] for a merchant code (`t: M`),
  /// [TransactionTypes.transfer] for a personal code (`t: U`).
  final String transactionType;

  /// Amount fixed in the code (`a`), or `null` when the payer chooses it.
  final String? amount;
  bool get merchant => transactionType == TransactionTypes.qrPayment;
}

const bankQrPrefix = 'BEAQR1';

/// `null` for anything that is not a well-formed bank QR.
BankQrHint? readBankQrHint(String payload) {
  final parts = payload.trim().split('.');
  if (parts.length != 3 || parts[0] != bankQrPrefix || parts[1].isEmpty) {
    return null;
  }
  try {
    final claims = jsonDecode(
      utf8.decode(base64Url.decode(base64Url.normalize(parts[1]))),
    );
    if (claims is! Map) return null;
    final type = switch (claims['t']) {
      'M' => TransactionTypes.qrPayment,
      'U' => TransactionTypes.transfer,
      _ => null,
    };
    if (type == null) return null;
    final amount = claims['a'];
    return BankQrHint(
      transactionType: type,
      amount: amount is String && amount.isNotEmpty ? amount : null,
    );
  } on FormatException {
    return null;
  }
}
