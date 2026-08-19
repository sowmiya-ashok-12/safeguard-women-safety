import 'dart:async';
import 'dart:convert';
import 'dart:io';
import '../core/constants.dart';

class WebSocketService {
  WebSocket? _socket;
  final StreamController<Map<String, dynamic>> _messageController =
      StreamController<Map<String, dynamic>>.broadcast();

  Stream<Map<String, dynamic>> get messages => _messageController.stream;
  bool get isConnected => _socket != null && _socket!.readyState == WebSocket.open;

  Future<void> connect(String trackingToken) async {
    await disconnect();
    try {
      final baseUrl = await AppConstants.getBaseUrl();
      final uri = Uri.parse(baseUrl);
      final wsScheme = uri.scheme == 'https' ? 'wss' : 'ws';
      final wsUrl = '$wsScheme://${uri.host}:${uri.port}/sos/ws/sos/$trackingToken';

      _socket = await WebSocket.connect(wsUrl).timeout(
        const Duration(seconds: 10),
      );

      _socket!.listen(
        (data) {
          try {
            final decoded = jsonDecode(data.toString());
            if (decoded is Map<String, dynamic>) {
              _messageController.add(decoded);
            }
          } catch (_) {}
        },
        onError: (e) {
          _socket = null;
        },
        onDone: () {
          _socket = null;
        },
      );
    } catch (_) {
      _socket = null;
    }
  }

  Future<void> disconnect() async {
    try {
      await _socket?.close();
    } catch (_) {}
    _socket = null;
  }

  void dispose() {
    disconnect();
    _messageController.close();
  }
}
