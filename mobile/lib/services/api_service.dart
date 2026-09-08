import 'dart:convert';
import 'package:http/http.dart' as http;
import '../core/constants.dart';
import '../core/storage.dart';
import 'video_upload_service.dart';

class ApiException implements Exception {
  final String message;
  final int? statusCode;
  final dynamic details;

  ApiException(this.message, {this.statusCode, this.details});

  @override
  String toString() => message;
}

class ApiService {
  static Future<Map<String, String>> _getHeaders({bool requiresAuth = true}) async {
    final headers = {
      'Content-Type': 'application/json',
      'Accept': 'application/json',
    };

    if (requiresAuth) {
      final token = await SecureStorageService.read(AppConstants.tokenKey);
      if (token != null && token.isNotEmpty) {
        headers['Authorization'] = 'Bearer $token';
      }
    }
    return headers;
  }

  static Future<dynamic> get(String endpoint, {bool requiresAuth = true}) async {
    try {
      final baseUrl = await AppConstants.getBaseUrl();
      final uri = Uri.parse('$baseUrl$endpoint');
      final headers = await _getHeaders(requiresAuth: requiresAuth);

      final response = await http.get(uri, headers: headers).timeout(
        const Duration(seconds: 15),
      );
      return _processResponse(response);
    } on http.ClientException {
      throw ApiException('Network connection failed. Please check your network connection.');
    } catch (e) {
      if (e is ApiException) rethrow;
      throw ApiException(e.toString());
    }
  }

  static Future<dynamic> post(
    String endpoint, {
    dynamic body,
    bool requiresAuth = true,
  }) async {
    try {
      final baseUrl = await AppConstants.getBaseUrl();
      final uri = Uri.parse('$baseUrl$endpoint');
      final headers = await _getHeaders(requiresAuth: requiresAuth);

      final response = await http.post(
        uri,
        headers: headers,
        body: body != null ? jsonEncode(body) : null,
      ).timeout(const Duration(seconds: 20));

      return _processResponse(response);
    } on http.ClientException {
      throw ApiException('Network connection failed. Please check your network connection.');
    } catch (e) {
      if (e is ApiException) rethrow;
      throw ApiException(e.toString());
    }
  }

  static Future<dynamic> put(
    String endpoint, {
    dynamic body,
    bool requiresAuth = true,
  }) async {
    try {
      final baseUrl = await AppConstants.getBaseUrl();
      final uri = Uri.parse('$baseUrl$endpoint');
      final headers = await _getHeaders(requiresAuth: requiresAuth);

      final response = await http.put(
        uri,
        headers: headers,
        body: body != null ? jsonEncode(body) : null,
      ).timeout(const Duration(seconds: 15));

      return _processResponse(response);
    } on http.ClientException {
      throw ApiException('Network connection failed.');
    } catch (e) {
      if (e is ApiException) rethrow;
      throw ApiException(e.toString());
    }
  }

  static Future<dynamic> delete(String endpoint, {bool requiresAuth = true}) async {
    try {
      final baseUrl = await AppConstants.getBaseUrl();
      final uri = Uri.parse('$baseUrl$endpoint');
      final headers = await _getHeaders(requiresAuth: requiresAuth);

      final response = await http.delete(uri, headers: headers).timeout(
        const Duration(seconds: 15),
      );

      return _processResponse(response);
    } on http.ClientException {
      throw ApiException('Network connection failed.');
    } catch (e) {
      if (e is ApiException) rethrow;
      throw ApiException(e.toString());
    }
  }

  static Future<dynamic> uploadMultipartFile(
    String endpoint,
    http.MultipartFile multipartFile, {
    Map<String, String>? extraFields,
    bool requiresAuth = true,
  }) async {
    try {
      final baseUrl = await AppConstants.getBaseUrl();
      final uri = Uri.parse('$baseUrl$endpoint');
      final request = http.MultipartRequest('POST', uri);

      if (requiresAuth) {
        final token = await SecureStorageService.read(AppConstants.tokenKey);
        if (token != null && token.isNotEmpty) {
          request.headers['Authorization'] = 'Bearer $token';
        }
      }

      if (extraFields != null) {
        request.fields.addAll(extraFields);
      }

      request.files.add(multipartFile);

      final streamedResponse = await request.send().timeout(
        const Duration(minutes: 3),
      );
      final response = await http.Response.fromStream(streamedResponse);

      return _processResponse(response);
    } on http.ClientException {
      throw ApiException('Network error during video evidence upload.');
    } catch (e) {
      if (e is ApiException) rethrow;
      throw ApiException(e.toString());
    }
  }

  static Future<dynamic> uploadMultipart(
    String endpoint,
    String fieldName,
    String filePath, {
    Map<String, String>? extraFields,
    bool requiresAuth = true,
    String? eventId,
  }) async {
    final parsedEventId = eventId ?? 'evidence';
    final multipartFile = await VideoUploadService.createMultipartFile(
      fieldName: fieldName,
      filePath: filePath,
      eventId: parsedEventId,
    );

    return uploadMultipartFile(
      endpoint,
      multipartFile,
      extraFields: extraFields,
      requiresAuth: requiresAuth,
    );
  }

  static dynamic _processResponse(http.Response response) {
    dynamic decoded;
    try {
      decoded = response.body.isNotEmpty ? jsonDecode(response.body) : null;
    } catch (_) {
      decoded = response.body;
    }

    if (response.statusCode >= 200 && response.statusCode < 300) {
      return decoded;
    }

    String errorMessage = 'Request failed with status: ${response.statusCode}';
    if (decoded is Map) {
      if (decoded['detail'] != null) {
        errorMessage = decoded['detail'].toString();
      } else if (decoded['message'] != null) {
        errorMessage = decoded['message'].toString();
      }
    }

    if (response.statusCode == 401) {
      throw ApiException('Session expired. Please log in again.', statusCode: 401);
    }

    throw ApiException(errorMessage, statusCode: response.statusCode, details: decoded);
  }
}
