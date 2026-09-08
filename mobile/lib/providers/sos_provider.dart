import 'dart:async';
import 'package:flutter/material.dart';
import 'package:geolocator/geolocator.dart';
import '../models/sos_event.dart';
import '../services/sos_service.dart';
import '../services/location_service.dart';
import '../services/pending_upload_service.dart';
import '../services/websocket_service.dart';

enum VideoUploadState { idle, recording, uploading, uploaded, failed, queued }
enum WhatsAppDeliveryState { idle, prepared, sending, sent, delivered, failed, configRequired }

class SosProvider extends ChangeNotifier {
  SosEvent? _activeEvent;
  Position? _currentPosition;
  final List<SosLocation> _locationHistory = [];
  
  StreamSubscription<Position>? _locationSubscription;
  final WebSocketService _wsService = WebSocketService();
  StreamSubscription<Map<String, dynamic>>? _wsSubscription;

  VideoUploadState _videoUploadState = VideoUploadState.idle;
  WhatsAppDeliveryState _whatsappState = WhatsAppDeliveryState.idle;
  String? _whatsappUrl;
  String? _errorMessage;
  bool _isLoading = false;

  // Emergency History state
  List<SosHistoryItem> _historyEvents = [];
  bool _isLoadingHistory = false;
  int _historyPage = 1;
  int _historyTotalCount = 0;
  int _historyTotalPages = 1;

  SosEvent? get activeEvent => _activeEvent;
  bool get isSosActive => _activeEvent != null && _activeEvent!.isActive;
  Position? get currentPosition => _currentPosition;
  List<SosLocation> get locationHistory => List.unmodifiable(_locationHistory);
  VideoUploadState get videoUploadState => _videoUploadState;
  WhatsAppDeliveryState get whatsappState => _whatsappState;
  String? get whatsappUrl => _whatsappUrl;
  String? get errorMessage => _errorMessage;
  bool get isLoading => _isLoading;

  List<SosHistoryItem> get historyEvents => List.unmodifiable(_historyEvents);
  bool get isLoadingHistory => _isLoadingHistory;
  int get historyPage => _historyPage;
  int get historyTotalCount => _historyTotalCount;
  int get historyTotalPages => _historyTotalPages;


  Future<bool> startSos() async {
    // Prevent duplicate activation if SOS is already active
    if (isSosActive) {
      return true;
    }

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
      _whatsappUrl = event.primaryDeepLink;

      // WhatsApp status determination
      if (event.notificationSent) {
        _whatsappState = WhatsAppDeliveryState.sent;
      } else if (event.preparedCount > 0) {
        _whatsappState = WhatsAppDeliveryState.prepared;
      } else if (event.errors.any((e) => e.toLowerCase().contains('missing') || e.toLowerCase().contains('config'))) {
        _whatsappState = WhatsAppDeliveryState.configRequired;
      } else if (event.errors.isNotEmpty || event.failedCount > 0) {
        _whatsappState = WhatsAppDeliveryState.failed;
      } else {
        _whatsappState = WhatsAppDeliveryState.idle;
      }

      _videoUploadState = VideoUploadState.recording;

      // 3. Start Live GPS stream with emergency background settings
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
    _locationSubscription = LocationService.getLocationStream(isEmergency: true).listen(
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

  Future<bool> checkAndRestoreActiveSos() async {
    try {
      final statusData = await SosService.getStatus();
      if (statusData['active'] == true && statusData['event_id'] != null) {
        final eventId = statusData['event_id'].toString();

        // If already tracking this exact session with an active GPS stream, do not duplicate
        if (_activeEvent != null && _activeEvent!.id == eventId && _locationSubscription != null) {
          return true;
        }

        final trackingToken = statusData['tracking_token']?.toString();
        final mapsUrl = statusData['maps_url']?.toString();
        final activatedAtStr = statusData['activated_at']?.toString();
        final activatedAt = activatedAtStr != null
            ? (DateTime.tryParse(activatedAtStr) ?? DateTime.now())
            : DateTime.now();

        _activeEvent = SosEvent(
          id: eventId,
          status: 'ACTIVE',
          activatedAt: activatedAt,
          latitude: _currentPosition?.latitude ?? 0.0,
          longitude: _currentPosition?.longitude ?? 0.0,
          mapsUrl: mapsUrl,
          trackingToken: trackingToken,
          notificationSent: true,
          errors: [],
        );

        // Resume Live GPS Stream with emergency background settings
        _startLiveLocationTracking(eventId);

        // Reconnect WebSocket if tracking token is present
        if (trackingToken != null && !_wsService.isConnected) {
          await _wsService.connect(trackingToken);
        }

        notifyListeners();
        return true;
      } else {
        // Backend indicates no active SOS
        if (_activeEvent != null) {
          await _locationSubscription?.cancel();
          _locationSubscription = null;
          await _wsService.disconnect();
          _activeEvent = null;
          _videoUploadState = VideoUploadState.idle;
          _whatsappState = WhatsAppDeliveryState.idle;
          notifyListeners();
        }
        return false;
      }
    } catch (_) {
      return false;
    }
  }

  Future<bool> uploadRecordedVideo(String filePath) async {
    if (_activeEvent == null) return false;
    final eventId = _activeEvent!.id;

    _videoUploadState = VideoUploadState.uploading;
    notifyListeners();

    try {
      final result = await SosService.uploadVideo(eventId, filePath);
      _videoUploadState = VideoUploadState.uploaded;
      _whatsappUrl = result['whatsapp_url']?.toString() ?? _whatsappUrl;
      
      // If notification was sent for video or prepared
      if (result['video_notification_sent'] == true) {
        _whatsappState = WhatsAppDeliveryState.sent;
      } else if (result['notification_status'] == 'prepared' ||
          (result['notifications'] is Map && (result['notifications']['prepared_count'] ?? 0) > 0)) {
        _whatsappState = WhatsAppDeliveryState.prepared;
      } else if (result['notification_status'] == 'failed') {
        _whatsappState = WhatsAppDeliveryState.failed;
      }
      notifyListeners();
      return true;
    } catch (e) {
      // Save offline queue for background retry
      await PendingUploadService.savePendingUpload(eventId, filePath);
      _videoUploadState = VideoUploadState.failed;
      _errorMessage = 'Emergency video upload failed. Please retry.';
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
      // 1. Stop location stream and foreground service
      await _locationSubscription?.cancel();
      _locationSubscription = null;

      // 2. Disconnect WebSocket
      await _wsSubscription?.cancel();
      _wsSubscription = null;
      await _wsService.disconnect();

      // 3. Cancel backend SOS
      if (_activeEvent != null) {
        await SosService.cancelSos();
      }

      _activeEvent = null;
      _videoUploadState = VideoUploadState.idle;
      _whatsappState = WhatsAppDeliveryState.idle;
      _whatsappUrl = null;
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

  Future<void> fetchHistory({
    bool refresh = false,
    String? status,
  }) async {
    if (refresh) {
      _historyPage = 1;
      _historyEvents = [];
    }

    _isLoadingHistory = true;
    notifyListeners();

    try {
      final res = await SosService.getHistory(
        page: _historyPage,
        limit: 10,
        status: status,
      );

      if (refresh || _historyPage == 1) {
        _historyEvents = res.events;
      } else {
        _historyEvents.addAll(res.events);
      }

      _historyTotalCount = res.totalCount;
      _historyTotalPages = res.totalPages;
    } catch (_) {
      // Keep existing list on failure
    } finally {
      _isLoadingHistory = false;
      notifyListeners();
    }
  }

  Future<void> loadNextHistoryPage({String? status}) async {
    if (_isLoadingHistory || _historyPage >= _historyTotalPages) return;
    _historyPage++;
    await fetchHistory(refresh: false, status: status);
  }

  @override
  void dispose() {
    _locationSubscription?.cancel();
    _wsSubscription?.cancel();
    _wsService.dispose();
    super.dispose();
  }
}

