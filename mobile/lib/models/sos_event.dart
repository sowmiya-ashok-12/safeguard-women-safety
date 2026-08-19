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
  final DateTime activatedAt;
  final DateTime? cancelledAt;
  final bool notificationSent;
  final List<String> errors;
  final List<String> evidenceUrls;

  SosEvent({
    required this.id,
    required this.status,
    required this.latitude,
    required this.longitude,
    this.trackingToken,
    this.mapsUrl,
    required this.activatedAt,
    this.cancelledAt,
    this.notificationSent = false,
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

    return SosEvent(
      id: json['event_id']?.toString() ?? json['id']?.toString() ?? '',
      status: json['status']?.toString() ?? 'ACTIVE',
      latitude: lat,
      longitude: lng,
      trackingToken: json['tracking_token']?.toString(),
      mapsUrl: json['maps_url']?.toString(),
      activatedAt: json['activated_at'] != null
          ? DateTime.tryParse(json['activated_at'].toString()) ?? DateTime.now()
          : DateTime.now(),
      cancelledAt: json['cancelled_at'] != null
          ? DateTime.tryParse(json['cancelled_at'].toString())
          : null,
      notificationSent: json['notification_sent'] == true,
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
      'activated_at': activatedAt.toIso8601String(),
      'cancelled_at': cancelledAt?.toIso8601String(),
      'notification_sent': notificationSent,
      'errors': errors,
      'evidence_urls': evidenceUrls,
    };
  }
}
