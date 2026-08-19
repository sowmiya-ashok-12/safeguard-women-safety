import 'dart:async';
import 'package:flutter/material.dart';
import 'package:geolocator/geolocator.dart';
import '../models/sos_event.dart';
import '../services/sos_service.dart';
import '../services/location_service.dart';
import '../services/pending_upload_service.dart';
import '../services/websocket_service.dart';

enum VideoUploadState { idle, recording, uploading, uploaded, failed, queued }
enum WhatsAppDeliveryState { idle, sending, sent, failed, configRequired }

class SosProvider extends ChangeNotifier {
  SosEvent? _activeEvent;
  Position? _currentPosition;
  final List<SosLocation> _locationHistory = [];
  
  StreamSubscription<Position>? _locationSubscription;
  final WebSocketService _wsService = WebSocketService();
  StreamSubscription<Map<String, dynamic>>? _wsSubscription;

  VideoUploadState _videoUploadState = VideoUploadState.idle;
  WhatsAppDeliveryState _whatsappState = WhatsAppDeliveryState.idle;
  String? _errorMessage;
  bool _isLoading = false;

  SosEvent? get activeEvent => _activeEvent;
  bool get isSosActive => _activeEvent != null && _activeEvent!.isActive;
  Position? get currentPosition => _currentPosition;
  List<SosLocation> get locationHistory => List.unmodifiable(_locationHistory);
  VideoUploadState get videoUploadState => _videoUploadState;
  WhatsAppDeliveryState get whatsappState => _whatsappState;
  String? get errorMessage => _errorMessage;
  bool get isLoading => _isLoading;

  Future<bool> startSos() async {
    _isLoading = true;
    _errorMessage = null;
    notifyListeners();

    try {
      // 1. Get GPS coordinates
      Position? position = await LocationService.getCurrentLocation();
      final double lat = position?.latitude ?? 0.0;
      final double lng = position?.longitude ?? 0.0;

      _currentPosition = position;
      if (position != null) {
        _locationHistory.add(SosLocation(
          latitude: lat,
          longitude: lng,
          timestamp: DateTime.now(),
        ));
      }

      // 2. Activate SOS on backend
      final event = await SosService.activateSos(latitude: lat, longitude: lng);
      _activeEvent = event;

      // WhatsApp status determination
      if (event.notificationSent) {
        _whatsappState = WhatsAppDeliveryState.sent;
      } else if (event.errors.any((e) => e.toLowerCase().contains('twilio configuration is missing'))) {
        _whatsappState = WhatsAppDeliveryState.configRequired;
      } else if (event.errors.isNotEmpty) {
        _whatsappState = WhatsAppDeliveryState.failed;
      } else {
        _whatsappState = WhatsAppDeliveryState.sent;
      }

      _videoUploadState = VideoUploadState.recording;

      // 3. Start Live GPS stream
      _startLiveLocationTracking(event.id);

      // 4. Connect WebSocket if tracking token available
      if (event.trackingToken != null) {
        await _wsService.connect(event.trackingToken!);
      }

      _isLoading = false;
      notifyListeners();
      return true;
    } catch (e) {
      _errorMessage = e.toString();
      _isLoading = false;
      notifyListeners();
      return false;
    }
  }

  void _startLiveLocationTracking(String eventId) {
    _locationSubscription?.cancel();
    _locationSubscription = LocationService.getLocationStream().listen(
      (pos) async {
        _currentPosition = pos;
        _locationHistory.add(SosLocation(
          latitude: pos.latitude,
          longitude: pos.longitude,
          timestamp: DateTime.now(),
        ));
        notifyListeners();

        try {
          await SosService.updateLocation(
            eventId,
            latitude: pos.latitude,
            longitude: pos.longitude,
          );
        } catch (_) {}
      },
      onError: (_) {},
    );
  }

  Future<bool> uploadRecordedVideo(String filePath) async {
    if (_activeEvent == null) return false;
    final eventId = _activeEvent!.id;

    _videoUploadState = VideoUploadState.uploading;
    notifyListeners();

    try {
      final result = await SosService.uploadVideo(eventId, filePath);
      _videoUploadState = VideoUploadState.uploaded;
      
      // If notification was sent for video
      if (result['video_notification_sent'] == true) {
        _whatsappState = WhatsAppDeliveryState.sent;
      }
      notifyListeners();
      return true;
    } catch (e) {
      // Save offline queue for background retry
      await PendingUploadService.savePendingUpload(eventId, filePath);
      _videoUploadState = VideoUploadState.queued;
      notifyListeners();
      return false;
    }
  }

  Future<void> retryPendingUploads() async {
    final pending = await PendingUploadService.getPendingUploads();
    for (final item in pending) {
      final eventId = item['event_id']?.toString();
      final filePath = item['file_path']?.toString();
      if (eventId != null && filePath != null) {
        try {
          await SosService.uploadVideo(eventId, filePath);
          await PendingUploadService.removePendingUpload(eventId);
        } catch (_) {}
      }
    }
  }

  Future<bool> cancelSos() async {
    _isLoading = true;
    notifyListeners();

    try {
      // 1. Stop location stream
      await _locationSubscription?.cancel();
      _locationSubscription = null;

      // 2. Disconnect WebSocket
      await _wsService.disconnect();

      // 3. Cancel backend SOS
      if (_activeEvent != null) {
        await SosService.cancelSos();
      }

      _activeEvent = null;
      _videoUploadState = VideoUploadState.idle;
      _whatsappState = WhatsAppDeliveryState.idle;
      _locationHistory.clear();
      _isLoading = false;
      notifyListeners();
      return true;
    } catch (e) {
      _errorMessage = e.toString();
      _isLoading = false;
      notifyListeners();
      return false;
    }
  }

  @override
  void dispose() {
    _locationSubscription?.cancel();
    _wsSubscription?.cancel();
    _wsService.dispose();
    super.dispose();
  }
}
