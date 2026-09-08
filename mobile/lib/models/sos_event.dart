class SosLocation {
  final double latitude;
  final double longitude;
  final DateTime timestamp;

  SosLocation({
    required this.latitude,
    required this.longitude,
    required this.timestamp,
  });

  factory SosLocation.fromJson(Map<String, dynamic> json) {
    return SosLocation(
      latitude: (json['latitude'] as num?)?.toDouble() ?? 0.0,
      longitude: (json['longitude'] as num?)?.toDouble() ?? 0.0,
      timestamp: json['timestamp'] != null
          ? DateTime.tryParse(json['timestamp'].toString()) ?? DateTime.now()
          : DateTime.now(),
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'latitude': latitude,
      'longitude': longitude,
      'timestamp': timestamp.toIso8601String(),
    };
  }
}

class SosEvent {
  final String id;
  final String status; // 'ACTIVE', 'CANCELLED'
  final double latitude;
  final double longitude;
  final String? trackingToken;
  final String? mapsUrl;
  final String? trackingUrl;
  final DateTime activatedAt;
  final DateTime? cancelledAt;
  final bool notificationSent;
  final int sentCount;
  final int preparedCount;
  final int failedCount;
  final String? primaryDeepLink;
  final List<String> errors;
  final List<String> evidenceUrls;

  SosEvent({
    required this.id,
    required this.status,
    required this.latitude,
    required this.longitude,
    this.trackingToken,
    this.mapsUrl,
    this.trackingUrl,
    required this.activatedAt,
    this.cancelledAt,
    this.notificationSent = false,
    this.sentCount = 0,
    this.preparedCount = 0,
    this.failedCount = 0,
    this.primaryDeepLink,
    this.errors = const [],
    this.evidenceUrls = const [],
  });

  bool get isActive => status == 'ACTIVE';

  factory SosEvent.fromJson(Map<String, dynamic> json) {
    List<String> parsedErrors = [];
    if (json['errors'] is List) {
      parsedErrors = (json['errors'] as List).map((e) => e.toString()).toList();
    }

    List<String> parsedEvidence = [];
    if (json['evidence_urls'] is List) {
      parsedEvidence = (json['evidence_urls'] as List).map((e) => e.toString()).toList();
    } else if (json['evidence'] is List) {
      for (final item in json['evidence'] as List) {
        if (item is Map && item['secure_url'] != null) {
          parsedEvidence.add(item['secure_url'].toString());
        }
      }
    }

    double lat = 0.0;
    double lng = 0.0;
    if (json['location'] is Map) {
      lat = (json['location']['latitude'] as num?)?.toDouble() ?? 0.0;
      lng = (json['location']['longitude'] as num?)?.toDouble() ?? 0.0;
    } else {
      lat = (json['latitude'] as num?)?.toDouble() ?? 0.0;
      lng = (json['longitude'] as num?)?.toDouble() ?? 0.0;
    }

    int sent = 0;
    int prepared = 0;
    int failed = 0;
    String? deepLink;
    if (json['notifications'] is Map) {
      final notifMap = json['notifications'] as Map;
      sent = (notifMap['sent_count'] as num?)?.toInt() ?? 0;
      prepared = (notifMap['prepared_count'] as num?)?.toInt() ?? 0;
      failed = (notifMap['failed_count'] as num?)?.toInt() ?? 0;
      if (notifMap['results'] is List) {
        for (final r in notifMap['results'] as List) {
          if (r is Map && r['deep_link'] != null) {
            deepLink = r['deep_link'].toString();
            break;
          }
        }
      }
    }

    return SosEvent(
      id: json['event_id']?.toString() ?? json['id']?.toString() ?? '',
      status: json['status']?.toString() ?? 'ACTIVE',
      latitude: lat,
      longitude: lng,
      trackingToken: json['tracking_token']?.toString(),
      mapsUrl: json['maps_url']?.toString(),
      trackingUrl: json['tracking_url']?.toString(),
      activatedAt: json['activated_at'] != null
          ? DateTime.tryParse(json['activated_at'].toString()) ?? DateTime.now()
          : DateTime.now(),
      cancelledAt: json['cancelled_at'] != null
          ? DateTime.tryParse(json['cancelled_at'].toString())
          : null,
      notificationSent: json['notification_sent'] == true,
      sentCount: sent,
      preparedCount: prepared,
      failedCount: failed,
      primaryDeepLink: deepLink,
      errors: parsedErrors,
      evidenceUrls: parsedEvidence,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'status': status,
      'latitude': latitude,
      'longitude': longitude,
      'tracking_token': trackingToken,
      'maps_url': mapsUrl,
      'tracking_url': trackingUrl,
      'activated_at': activatedAt.toIso8601String(),
      'cancelled_at': cancelledAt?.toIso8601String(),
      'notification_sent': notificationSent,
      'sent_count': sentCount,
      'prepared_count': preparedCount,
      'failed_count': failedCount,
      'primary_deep_link': primaryDeepLink,
      'errors': errors,
      'evidence_urls': evidenceUrls,
    };
  }
}

class SosHistoryItem {
  final String id;
  final String status;
  final DateTime? activatedAt;
  final DateTime? cancelledAt;
  final int? durationSeconds;
  final double? latitude;
  final double? longitude;
  final String? mapsUrl;
  final String? trackingUrl;
  final int locationCount;
  final int evidenceCount;
  final bool videoNotificationSent;

  SosHistoryItem({
    required this.id,
    required this.status,
    this.activatedAt,
    this.cancelledAt,
    this.durationSeconds,
    this.latitude,
    this.longitude,
    this.mapsUrl,
    this.trackingUrl,
    this.locationCount = 0,
    this.evidenceCount = 0,
    this.videoNotificationSent = false,
  });

  bool get isActive => status == 'ACTIVE';

  String get durationFormatted {
    if (durationSeconds == null) return 'Active';
    final minutes = durationSeconds! ~/ 60;
    final seconds = durationSeconds! % 60;
    if (minutes == 0) return '${seconds}s';
    return '${minutes}m ${seconds}s';
  }

  factory SosHistoryItem.fromJson(Map<String, dynamic> json) {
    return SosHistoryItem(
      id: json['event_id']?.toString() ?? json['id']?.toString() ?? '',
      status: json['status']?.toString() ?? 'CANCELLED',
      activatedAt: json['activated_at'] != null
          ? DateTime.tryParse(json['activated_at'].toString())
          : null,
      cancelledAt: json['cancelled_at'] != null
          ? DateTime.tryParse(json['cancelled_at'].toString())
          : null,
      durationSeconds: (json['duration_seconds'] as num?)?.toInt(),
      latitude: (json['latitude'] as num?)?.toDouble(),
      longitude: (json['longitude'] as num?)?.toDouble(),
      mapsUrl: json['maps_url']?.toString(),
      trackingUrl: json['tracking_url']?.toString(),
      locationCount: (json['location_count'] as num?)?.toInt() ?? 0,
      evidenceCount: (json['evidence_count'] as num?)?.toInt() ?? 0,
      videoNotificationSent: json['video_notification_sent'] == true,
    );
  }
}

class SosHistoryResponse {
  final bool success;
  final int page;
  final int limit;
  final int totalCount;
  final int totalPages;
  final List<SosHistoryItem> events;

  SosHistoryResponse({
    required this.success,
    required this.page,
    required this.limit,
    required this.totalCount,
    required this.totalPages,
    required this.events,
  });

  factory SosHistoryResponse.fromJson(Map<String, dynamic> json) {
    List<SosHistoryItem> list = [];
    if (json['events'] is List) {
      list = (json['events'] as List)
          .map((item) => SosHistoryItem.fromJson(item as Map<String, dynamic>))
          .toList();
    }
    return SosHistoryResponse(
      success: json['success'] == true,
      page: (json['page'] as num?)?.toInt() ?? 1,
      limit: (json['limit'] as num?)?.toInt() ?? 10,
      totalCount: (json['total_count'] as num?)?.toInt() ?? 0,
      totalPages: (json['total_pages'] as num?)?.toInt() ?? 1,
      events: list,
    );
  }
}

class SosNotificationLog {
  final String id;
  final String notificationType;
  final String provider;
  final String status;
  final bool autoDelivered;
  final String recipientName;
  final String recipientPhone;
  final DateTime? attemptedAt;

  SosNotificationLog({
    required this.id,
    required this.notificationType,
    required this.provider,
    required this.status,
    required this.autoDelivered,
    required this.recipientName,
    required this.recipientPhone,
    this.attemptedAt,
  });

  factory SosNotificationLog.fromJson(Map<String, dynamic> json) {
    return SosNotificationLog(
      id: json['id']?.toString() ?? '',
      notificationType: json['notification_type']?.toString() ?? 'emergency',
      provider: json['provider']?.toString() ?? 'unknown',
      status: json['status']?.toString() ?? 'unknown',
      autoDelivered: json['auto_delivered'] == true,
      recipientName: json['recipient_name']?.toString() ?? 'Emergency Contact',
      recipientPhone: json['recipient_phone']?.toString() ?? '',
      attemptedAt: json['attempted_at'] != null
          ? DateTime.tryParse(json['attempted_at'].toString())
          : null,
    );
  }
}

class SosTimelineItem {
  final String type; // 'SOS_ACTIVATED', 'LOCATION_UPDATED', 'NOTIFICATION_DISPATCHED', 'EVIDENCE_RECORDED', 'SOS_RESOLVED'
  final String title;
  final String description;
  final DateTime timestamp;
  final Map<String, dynamic> data;

  SosTimelineItem({
    required this.type,
    required this.title,
    required this.description,
    required this.timestamp,
    this.data = const {},
  });

  factory SosTimelineItem.fromJson(Map<String, dynamic> json) {
    return SosTimelineItem(
      type: json['type']?.toString() ?? 'UNKNOWN',
      title: json['title']?.toString() ?? '',
      description: json['description']?.toString() ?? '',
      timestamp: json['timestamp'] != null
          ? DateTime.tryParse(json['timestamp'].toString()) ?? DateTime.now()
          : DateTime.now(),
      data: json['data'] is Map<String, dynamic> ? json['data'] : {},
    );
  }
}

