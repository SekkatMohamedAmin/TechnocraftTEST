import 'dart:convert';
import 'dart:io';
import 'package:bea_mobile/core/camera/card_scan.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('two-sided labels, RTL numerals and missing values', () {
    expect(
      parseCardText([
        'Nom / Surname',
        'ESSAI',
        'Prénom(s): Lina',
        'Date de naissance',
        'Adresse : 12 rue du Test',
        'البلدة : بلدية',
        'الرمز البريدي : ١٦٠٠٠',
        'N° DE LA CARTE : 012345678',
        'Wilaya',
      ]),
      {
        'last_name': 'ESSAI',
        'first_name': 'Lina',
        'address_line': '12 rue du Test',
        'commune': 'البلدة',
        'postal_code': '16000',
        'document_number': '012345678',
      },
    );
  });

  test(
    'reads names from Algerian machine-readable lines without guessing an address',
    () {
      expect(
        parseCardText([
          'IDDZA1234567890<<<<<<<<<<<<',
          'ESSAI<<LINA<MARIA<<<<<<<<<<',
        ]),
        {'last_name': 'ESSAI', 'first_name': 'LINA MARIA'},
      );
      expect(parseCardText(['P<DZAESSAI<<LINA<<<<<<<<<<<<']), {
        'last_name': 'ESSAI',
        'first_name': 'LINA',
      });
      expect(parseCardText(['ALGERIE', '00000']), isEmpty);
    },
  );

  test('partial OCR failure preserves the readable side', () async {
    const channel = MethodChannel('bea/card_text');
    final messenger =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(channel, (call) async {
      if ((call.arguments as Uint8List).first == 1)
        throw PlatformException(code: 'TEXT_UNAVAILABLE');
      return ['Adresse:', '8 rue du Test'];
    });
    addTearDown(() => messenger.setMockMethodCallHandler(channel, null));
    expect(
      await readCardFields([
        Uint8List.fromList([1]),
        Uint8List.fromList([2]),
      ]),
      {'address_line': '8 rue du Test'},
    );
  });

  test(
    'a detected still is cropped to JPEG and missing corners request a retake',
    () async {
      final dir = await Directory.systemTemp.createTemp('synthetic-scan-');
      addTearDown(() => dir.delete(recursive: true));
      final file = File('${dir.path}/card.png');
      await file.writeAsBytes(
        base64Decode(
          'iVBORw0KGgoAAAANSUhEUgAAAKAAAABkCAAAAAAk3WRTAAAAcElEQVR4nO3OQQ3AIAAAMd5TPPlI2OOWQKBV0PFsbqwOfBGsBCvBSrASrAQrwUqwEqwEK8HqnOD7M0FBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBwTuCqwhWgpVgJVgJVoKVYCVYCVaClWAlWE0RvyhIxqyQEgAAAABJRU5ErkJggg==',
        ),
      );
      const channel = MethodChannel('com.oguzhan.document_scan/detector');
      final messenger =
          TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
      bool found = true;
      messenger.setMockMethodCallHandler(channel, (call) async {
        expect(call.method, 'detectFile');
        expect(call.arguments['path'], file.path);
        return found
            ? {
                'topLeftX': .25,
                'topLeftY': .25,
                'topRightX': .75,
                'topRightY': .25,
                'bottomRightX': .75,
                'bottomRightY': .75,
                'bottomLeftX': .25,
                'bottomLeftY': .75,
              }
            : null;
      });
      addTearDown(() => messenger.setMockMethodCallHandler(channel, null));
      final scan = await cropCardPhoto(file.path);
      expect(scan!.width, closeTo(80, 1));
      expect(scan.height, closeTo(50, 1));
      expect(scan.bytes.take(3), [0xff, 0xd8, 0xff]);
      found = false;
      expect(await cropCardPhoto(file.path), isNull);
    },
  );
}
