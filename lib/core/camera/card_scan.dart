import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:document_scan/document_scan.dart';
import 'package:flutter/services.dart';

/// Detect on the still so the crop uses the photo's coordinate space.
Future<DocumentCorners?> findCardCorners(String path) async {
  try {
    return await DocumentScanner().detectCorners(
      ScanInput.file(path),
      sensitivity: DetectionSensitivity.lenient,
    );
  } on PlatformException {
    return null; // The user can position the four handles manually.
  } on MissingPluginException {
    return null;
  }
}

Future<ScannedDocument?> cropCardPhoto(
  Uint8List bytes,
  int width,
  int height,
  DocumentCorners corners,
) => const DocumentProcessor().crop(
  ScanInput.bytes(bytes, width: width, height: height),
  corners,
  output: ScanOutputFormat.jpeg,
  background: !kIsWeb,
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

// TD1 identity cards and TD3 passports include check digits after the
// document number and dates. An OCR error must not turn into a suggested ID.
String? _checkedMrzValue(String line, int start, int length) {
  final value = line.substring(start, start + length);
  const alphabet = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ';
  const weights = [7, 3, 1];
  var sum = 0;
  for (var i = 0; i < value.length; i++) {
    final digit = value[i] == '<' ? 0 : alphabet.indexOf(value[i]);
    if (digit < 0) return null;
    sum += digit * weights[i % 3];
  }
  if ((sum % 10).toString() != line[start + length]) return null;
  return value.replaceFirst(RegExp(r'<+$'), '');
}

String? _mrzDate(String line, int start) {
  final value = _checkedMrzValue(line, start, 6);
  if (value == null || !RegExp(r'^\d{6}$').hasMatch(value)) return null;
  final month = value.substring(2, 4);
  final day = value.substring(4);
  if (int.parse(month) < 1 ||
      int.parse(month) > 12 ||
      int.parse(day) < 1 ||
      int.parse(day) > 31) {
    return null;
  }
  // The printed MRZ encodes only a two-digit year.
  return '$day/$month/${value.substring(0, 2)}';
}

Map<String, String> _mrzFields(Iterable<String> rows) {
  final fields = <String, String>{};
  bool card = false, passport = false;
  void add(String key, String? value) {
    if (value != null && value.isNotEmpty) fields.putIfAbsent(key, () => value);
  }

  for (final raw in rows) {
    final row = raw.replaceAll(' ', '');
    if (!RegExp(r'^[A-Z0-9<]+$').hasMatch(row)) continue;
    if (RegExp(r'^(ID|I<)DZA').hasMatch(row)) {
      card = true;
      if (row.length == 30) add('document_number', _checkedMrzValue(row, 5, 9));
      continue;
    }
    if (row.startsWith('P<DZA')) passport = true;
    if (!card && !passport) continue;
    final names = RegExp(
      r'^([A-Z]+(?:<[A-Z]+)*)<<([A-Z]+(?:<[A-Z]+)*)<*$',
    ).firstMatch(row.replaceFirst(RegExp(r'^P<DZA'), ''));
    if (names != null) {
      add('last_name', names[1]!.replaceAll('<', ' '));
      add('first_name', names[2]!.replaceAll('<', ' '));
    } else if ((card && row.length == 30 && RegExp(r'^\d{7}').hasMatch(row)) ||
        (passport && row.length == 44 && !row.startsWith('P<'))) {
      if (passport) add('document_number', _checkedMrzValue(row, 0, 9));
      final birth = _mrzDate(row, card ? 0 : 13);
      final expiry = _mrzDate(row, card ? 8 : 21);
      add('birth_date', birth);
      add('expiry_date', expiry);
      if (birth != null && expiry != null) {
        final sex = row[card ? 7 : 20];
        if (sex == 'F' || sex == 'M') add('sex', sex);
        final nationality = row.substring(card ? 15 : 10, card ? 18 : 13);
        if (RegExp(r'^[A-Z]{3}$').hasMatch(nationality)) {
          add('nationality', nationality);
        }
      }
    }
  }
  return fields;
}

/// Accept inline and next-line values, including right-to-left OCR output.
Map<String, String> parseCardText(Iterable<String> lines) {
  final fields = <String, String>{};
  String? pending;
  for (final raw in lines) {
    final line = _normalizeDigits(raw.trim());
    if (line.isEmpty) continue;
    final mrz = line.replaceAll(' ', '');
    if (mrz.contains('<')) {
      pending = null;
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
  return {..._mrzFields(lines), ...fields};
}

Future<Map<String, String>> readCardFields(Iterable<Uint8List> photos) async {
  const reader = MethodChannel('bea/card_text');
  final fields = <String, String>{};
  for (final photo in photos) {
    try {
      final lines = await reader.invokeListMethod<String>('read', photo);
      for (final entry in parseCardText(lines ?? const []).entries) {
        fields.putIfAbsent(entry.key, () => entry.value);
      }
    } on MissingPluginException {
      break; // Desktop and web can still complete the editable review.
    } on PlatformException {
      continue; // The other side may still be readable.
    }
  }
  return fields;
}

/// Center an ID-shaped starting frame when the still has no detected edges.
DocumentCorners defaultCardSelection(int width, int height) {
  final frameWidth = (0.85 * height * 1.586 / width).clamp(0.0, 0.85);
  final frameHeight = frameWidth * width / (1.586 * height);
  final x = (1 - frameWidth) / 2;
  final y = (1 - frameHeight) / 2;
  return DocumentCorners(
    topLeft: (x: x, y: y),
    topRight: (x: 1 - x, y: y),
    bottomRight: (x: 1 - x, y: 1 - y),
    bottomLeft: (x: x, y: 1 - y),
  );
}
