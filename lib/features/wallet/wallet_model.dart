class WalletSnapshot {
  const WalletSnapshot({
    required this.balance,
    required this.currency,
    required this.status,
  });

  final String balance;
  final String currency;
  final String status;

  factory WalletSnapshot.fromJson(Map<String, dynamic> json) {
    final balance = json['balance'];
    final currency = json['currency'];
    final status = json['status'];
    if (balance is! String ||
        !RegExp(r'^-?\d+(\.\d{1,2})?$').hasMatch(balance) ||
        currency is! String ||
        currency.isEmpty ||
        status is! String ||
        status.isEmpty) {
      throw const FormatException('Invalid wallet response');
    }
    return WalletSnapshot(balance: balance, currency: currency, status: status);
  }
}
