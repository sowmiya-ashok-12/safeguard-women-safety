import '../models/sos_event.dart';
import 'api_service.dart';

class SosService {
  static Future<SosEvent> activateSos({
    required double latitude,
    required double longitude,
  }) async {
    final response = await ApiService.post(
      '/sos/activate',
      body: {
        'latitude': latitude,
        'longitude': longitude,
      },
      requiresAuth: true,
    );

    if (response is Map<String, dynamic>) {
      return SosEvent.fromJson(response);
    }
    throw ApiException('Invalid response when activating SOS');
  }

  static Future<void> updateLocation(
    String eventId, {
    required double latitude,
    required double longitude,
  }) async {
    await ApiService.post(
      '/sos/$eventId/location',
      body: {
        'latitude': latitude,
        'longitude': longitude,
      },
      requiresAuth: true,
    );
  }

  static Future<Map<String, dynamic>> getStatus() async {
    final response = await ApiService.get('/sos/status', requiresAuth: true);
    if (response is Map<String, dynamic>) {
      return response;
    }
    return {'active': false};
  }

  static Future<Map<String, dynamic>> cancelSos() async {
    final response = await ApiService.post('/sos/cancel', requiresAuth: true);
    if (response is Map<String, dynamic>) {
      return response;
    }
    return {'status': 'CANCELLED'};
  }

  static Future<Map<String, dynamic>> uploadVideo(
    String eventId,
    String filePath,
  ) async {
    final response = await ApiService.uploadMultipart(
      '/sos/$eventId/video',
      'file',
      filePath,
      requiresAuth: true,
    );

    if (response is Map<String, dynamic>) {
      return response;
    }
    throw ApiException('Invalid server response from video upload');
  }

  static Future<Map<String, dynamic>> uploadEvidence(
    String eventId,
    String filePath,
  ) async {
    final response = await ApiService.uploadMultipart(
      '/sos/$eventId/evidence',
      'file',
      filePath,
      requiresAuth: true,
    );

    if (response is Map<String, dynamic>) {
      return response;
    }
    throw ApiException('Invalid server response from evidence upload');
  }


  static Future<Map<String, dynamic>> testWhatsApp() async {
    final response = await ApiService.post(
      '/whatsapp/test',
      requiresAuth: true,
    );
    if (response is Map<String, dynamic>) {
      return response;
    }
    throw ApiException('Invalid WhatsApp test response');
  }

  static Future<void> revokeVideoToken(String eventId) async {
    await ApiService.post('/sos/$eventId/video/revoke', requiresAuth: true);
  }
}
