import '../models/contact.dart';
import 'api_service.dart';

class ContactService {
  static Future<List<EmergencyContact>> getContacts() async {
    final response = await ApiService.get('/contacts', requiresAuth: true);
    if (response is List) {
      return response.map((item) => EmergencyContact.fromJson(item as Map<String, dynamic>)).toList();
    }
    return [];
  }

  static Future<EmergencyContact> createContact({
    required String name,
    required String phone,
    required String relationship,
  }) async {
    final response = await ApiService.post(
      '/contacts',
      body: {
        'name': name.trim(),
        'phone': phone.trim(),
        'relationship': relationship.trim(),
      },
      requiresAuth: true,
    );

    if (response is Map<String, dynamic>) {
      return EmergencyContact.fromJson(response);
    }
    throw ApiException('Failed to create emergency contact');
  }

  static Future<EmergencyContact> updateContact(
    String contactId, {
    String? name,
    String? phone,
    String? relationship,
  }) async {
    final body = <String, dynamic>{};
    if (name != null) body['name'] = name.trim();
    if (phone != null) body['phone'] = phone.trim();
    if (relationship != null) body['relationship'] = relationship.trim();

    final response = await ApiService.put(
      '/contacts/$contactId',
      body: body,
      requiresAuth: true,
    );

    if (response is Map<String, dynamic>) {
      return EmergencyContact.fromJson(response);
    }
    throw ApiException('Failed to update emergency contact');
  }

  static Future<void> deleteContact(String contactId) async {
    await ApiService.delete('/contacts/$contactId', requiresAuth: true);
  }
}
