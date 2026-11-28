import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'ws_client.dart';

class _IoGuidanceSocket implements GuidanceSocket {
  _IoGuidanceSocket(this._socket) {
    _sub = _socket.listen(
      _onData,
      onError: (_) => _finishPending(null),
      onDone: () {
        _closed = true;
        _finishPending(null);
      },
      cancelOnError: true,
    );
  }

  final WebSocket _socket;
  late final StreamSubscription<dynamic> _sub;
  Completer<Map<String, dynamic>?>? _pending;
  bool _closed = false;

  @override
  bool get isClosed => _closed || _socket.readyState != WebSocket.open;

  void _onData(dynamic data) {
    final pending = _pending;
    if (pending == null || pending.isCompleted) return;
    _pending = null;
    if (data is String) {
      try {
        final decoded = jsonDecode(data);
        if (decoded is Map<String, dynamic>) {
          pending.complete(decoded);
          return;
        }
      } catch (_) {
        // Fall through with null on malformed JSON frame.
      }
    }
    pending.complete(null);
  }

  void _finishPending(Map<String, dynamic>? value) {
    final pending = _pending;
    _pending = null;
    if (pending != null && !pending.isCompleted) {
      pending.complete(value);
    }
  }

  @override
  Future<Map<String, dynamic>?> sendBinaryAndReceiveJson(
    Uint8List payload, {
    Duration timeout = const Duration(milliseconds: 1800),
  }) async {
    if (isClosed) return null;
    if (_pending != null && !_pending!.isCompleted) {
      return null;
    }
    final completer = Completer<Map<String, dynamic>?>();
    _pending = completer;
    try {
      _socket.add(payload);
      return await completer.future.timeout(
        timeout,
        onTimeout: () {
          if (identical(_pending, completer)) _pending = null;
          return null;
        },
      );
    } catch (_) {
      if (identical(_pending, completer)) _pending = null;
      _closed = true;
      return null;
    }
  }

  @override
  Future<void> close() async {
    _closed = true;
    _finishPending(null);
    await _sub.cancel();
    try {
      await _socket.close().timeout(const Duration(milliseconds: 400));
    } catch (_) {
      // Best-effort socket shutdown.
    }
  }
}

Future<GuidanceSocket?> connectGuidanceSocket(
  Uri uri, {
  Map<String, String> headers = const {},
}) async {
  try {
    final socket = await WebSocket.connect(
      uri.toString(),
      headers: headers.isEmpty ? null : headers,
    ).timeout(const Duration(seconds: 3));
    return _IoGuidanceSocket(socket);
  } catch (_) {
    return null;
  }
}
