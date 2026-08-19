import 'dart:convert';
import '../core/constants.dart';
import '../core/storage.dart';
import '../models/user.dart';
import 'api_service.dart';

class AuthService {
  static Future<User> register({
    required String name,
    required String email,
    required String password,
  }) async {
    final response = await ApiService.post(
      '/auth/register',
      body: {
        'name': name.trim(),
        'email': email.trim().toLowerCase(),
        'password': password,
      },
      requiresAuth: false,
    );

    if (response is Map<String, dynamic>) {
      return User.fromJson(response);
    }
    throw ApiException('Invalid registration response from server');
  }

  static Future<String> login({
    required String email,
    required String password,
  }) async {
    final response = await ApiService.post(
      '/auth/login',
      body: {
        'email': email.trim().toLowerCase(),
        'password': password,
      },
      requiresAuth: false,
    );

    if (response is Map<String, dynamic> && response['access_token'] != null) {
      final token = response['access_token'].toString();
      await SecureStorageService.write(AppConstants.tokenKey, token);
      return token;
    }
    throw ApiException('Invalid credentials or missing token in server response');
  }

  static Future<User> getMe() async {
    final response = await ApiService.get('/users/me', requiresAuth: true);
    if (response is Map<String, dynamic>) {
      final user = User.fromJson(response);
      await SecureStorageService.write(AppConstants.userKey, jsonEncode(user.toJson()));
      return user;
    }
    throw ApiException('Failed to retrieve user profile');
  }

  static Future<User?> getCachedUser() async {
    try {
      final raw = await SecureStorageService.read(AppConstants.userKey);
      if (raw != null && raw.isNotEmpty) {
        final decoded = jsonDecode(raw);
        if (decoded is Map<String, dynamic>) {
          return User.fromJson(decoded);
        }
      }
    } catch (_) {}
    return null;
  }

  static Future<String?> getToken() async {
    return await SecureStorageService.read(AppConstants.tokenKey);
  }

  static Future<void> logout() async {
    await SecureStorageService.delete(AppConstants.tokenKey);
    await SecureStorageService.delete(AppConstants.userKey);
  }
}
