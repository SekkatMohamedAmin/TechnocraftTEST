class PaymentAuthorizeRequest {
  const PaymentAuthorizeRequest({
    required this.amount,
    required this.currency,
    required this.recipientReference,
    required this.verificationSessionId,
  });

  final String amount;
  final String currency;
  final String recipientReference;
  final String verificationSessionId;

  Map<String, Object> toJson() => {
    'amount': amount,
    'currency': currency,
    'recipient_reference': recipientReference,
    'verification_session_id': verificationSessionId,
  };
}
