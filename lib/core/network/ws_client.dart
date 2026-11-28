import 'dart:async';
import 'dart:typed_data';

import 'ws_client_web.dart' if (dart.library.io) 'ws_client_io.dart' as impl;

abstract class GuidanceSocket {
  bool get isClosed;
  Future<Map<String, dynamic>?> sendBinaryAndReceiveJson(
    Uint8List payload, {
    Duration timeout = const Duration(milliseconds: 1800),
  });
  Future<void> close();
}

Future<GuidanceSocket?> connectGuidanceSocket(
  Uri uri, {
  Map<String, String> headers = const {},
}) => impl.connectGuidanceSocket(uri, headers: headers);
