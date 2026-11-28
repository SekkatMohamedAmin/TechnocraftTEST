import 'package:document_scan/document_scan.dart';
import 'package:flutter/services.dart';

/// Detect on the still itself because camera previews and photos may use
/// different aspect ratios. Keep the original colours for biometric matching.
Future<ScannedDocument?> cropCardPhoto(String path) => DocumentScanner().scan(
  ScanInput.file(path),
  filter: ScanFilter.none,
  output: ScanOutputFormat.jpeg,
);

/// Names shared by the OCR parser, review form and KYC dossier.
const cardIdentityLabels = {
  'last_name': 'Nom',
  'first_name': 'Prénom',
  'birth_date': 'Date de naissance',
  'birth_place': 'Lieu de naissance',
  'nationality': 'Nationalité',
  'sex': 'Sexe',
  'national_id_number': 'Numéro d’identification national',
  'document_number': 'Numéro du document',
  'issue_date': 'Date de délivrance',
  'expiry_date': 'Date d’expiration',
  'issuing_authority': 'Autorité de délivrance',
  'blood_group': 'Groupe sanguin',
};

final _labels =
    {
      'address_line':
          r'adresse(?: de (?:résidence|domicile))?|domicile|address|العنوان|عنوان السكن',
      'commune': r'commune(?: de résidence)?|municipality|بلدية(?: الإقامة)?',
      'wilaya': r'wilaya(?: de résidence)?|ولاية(?: الإقامة)?',
      'postal_code': r'code postal|postal code|الرمز البريدي',
      'first_name':
          r'pr[ée]nom(?:\(s\)|s)?|given names?|first names?|(?:ال)?[اإ]سم',
      'last_name': r'nom(?: de famille)?|surname|(?:ال)?لقب',
      'birth_date':
          r'date de naissance|date of birth|تاريخ (?:الميلاد|الولادة)',
      'birth_place':
          r'lieu de naissance|place of birth|مكان (?:الميلاد|الولادة)',
      'nationality': r'nationalit[ée]|nationality|الجنسية',
      'sex': r'sexe?|الجنس',
      'national_id_number':
          r'n\.?i\.?n\.?|num[ée]ro d[’\x27 ]identification national(?:e)?|رقم التعريف الوطني',
      'document_number':
          r'(?:n[°ºo]\.?|num[ée]ro)(?: de la| de| du)? (?:carte|document|passeport|pièce)(?: d[’\x27]identit[ée])?|(?:document|passport) (?:no\.?|number)|رقم (?:البطاقة|الوثيقة|جواز السفر)',
      'issue_date':
          r'date de d[ée]livrance|date of issue|تاريخ (?:الإصدار|الاصدار)',
      'expiry_date':
          r'date (?:d[’\x27 ]expiration|de fin de validité)|date of expiry|تاريخ (?:الانتهاء|انتهاء الصلاحية|نهاية الصلاحية)',
      'issuing_authority':
          r'autorit[ée](?: de d[ée]livrance)?|issued by|سلطة الإصدار',
      'blood_group': r'groupe sanguin|فصيلة الدم|زمرة الدم',
    }.map(
      (key, pattern) => MapEntry(
        key,
        RegExp(
          '^(?:$pattern)'
          r'(?=$|[\s:/：-])[\s:/：-]*',
          caseSensitive: false,
        ),
      ),
    );

({String key, String value})? _labelled(String text) {
  for (final entry in _labels.entries) {
    final match = entry.value.firstMatch(text);
    if (match != null) {
      return (key: entry.key, value: text.substring(match.end).trim());
    }
  }
  return null;
}

String _normalizeDigits(String text) =>
    text.replaceAllMapped(RegExp('[٠-٩۰-۹]'), (match) {
      final code = match[0]!.codeUnitAt(0);
      return (code - (code >= 0x06f0 ? 0x06f0 : 0x0660)).toString();
    });

/// Accept inline and next-line values, including right-to-left OCR output.
Map<String, String> parseCardText(Iterable<String> lines) {
  final fields = <String, String>{};
  String? pending;
  bool hasAlgerianMrz = false;
  for (final raw in lines) {
    final line = _normalizeDigits(raw.trim());
    if (line.isEmpty) continue;
    final mrz = line.replaceAll(' ', '');
    if (mrz.contains('<')) {
      pending = null;
      if (RegExp(r'^(ID|P<)DZA').hasMatch(mrz)) hasAlgerianMrz = true;
      if (hasAlgerianMrz) {
        final names = RegExp(
          r'^([A-Z]+(?:<[A-Z]+)*)<<([A-Z]+(?:<[A-Z]+)*)<*$',
        ).firstMatch(mrz.replaceFirst(RegExp(r'^P<DZA'), ''));
        if (names != null) {
          fields.putIfAbsent('last_name', () => names[1]!.replaceAll('<', ' '));
          fields.putIfAbsent(
            'first_name',
            () => names[2]!.replaceAll('<', ' '),
          );
        }
      }
      continue;
    }
    var label = _labelled(line);
    if (label == null) {
      final parts = line.split(RegExp('[:：]'));
      if (parts.length == 2) {
        final suffix = _labelled(parts.last.trim());
        if (suffix != null && suffix.value.isEmpty) {
          label = (key: suffix.key, value: parts.first.trim());
        }
      }
    }
    var value = label?.value ?? line;
    if (label != null) {
      pending = label.key;
      // Bilingual headings may repeat the label in a second language.
      final translation = _labelled(value);
      if (translation?.key == pending) value = translation!.value;
    }
    if (pending == null || value.isEmpty) continue;
    if (value.length <= 200 &&
        (pending != 'postal_code' || RegExp(r'^\d{5}$').hasMatch(value))) {
      fields.putIfAbsent(pending, () => value);
    }
    pending = null;
  }
  return fields;
}

Future<Map<String, String>> readCardFields(Iterable<Uint8List> photos) async {
  const reader = MethodChannel('bea/card_text');
  final fields = <String, String>{};
  for (final photo in photos) {
    try {
      final lines = await reader.invokeListMethod<String>('read', photo);
      fields.addAll(parseCardText(lines ?? const []));
    } on MissingPluginException {
      break; // Desktop and web can still complete the editable review.
    } on PlatformException {
      continue; // The other side may still be readable.
    }
  }
  return fields;
}
