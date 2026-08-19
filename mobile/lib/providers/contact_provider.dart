import 'package:flutter/material.dart';
import '../models/contact.dart';
import '../services/contact_service.dart';

class ContactProvider extends ChangeNotifier {
  List<EmergencyContact> _contacts = [];
  bool _isLoading = false;
  String? _errorMessage;

  List<EmergencyContact> get contacts => List.unmodifiable(_contacts);
  bool get isLoading => _isLoading;
  String? get errorMessage => _errorMessage;
  int get count => _contacts.length;
  bool get hasContacts => _contacts.isNotEmpty;

  Future<void> fetchContacts() async {
    _isLoading = true;
    _errorMessage = null;
    notifyListeners();

    try {
      _contacts = await ContactService.getContacts();
    } catch (e) {
      _errorMessage = e.toString();
    } finally {
      _isLoading = false;
      notifyListeners();
    }
  }

  Future<bool> addContact({
    required String name,
    required String phone,
    required String relationship,
  }) async {
    _isLoading = true;
    _errorMessage = null;
    notifyListeners();

    try {
      final newContact = await ContactService.createContact(
        name: name,
        phone: phone,
        relationship: relationship,
      );
      _contacts.add(newContact);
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

  Future<bool> updateContact(
    String contactId, {
    String? name,
    String? phone,
    String? relationship,
  }) async {
    _isLoading = true;
    _errorMessage = null;
    notifyListeners();

    try {
      final updated = await ContactService.updateContact(
        contactId,
        name: name,
        phone: phone,
        relationship: relationship,
      );
      final index = _contacts.indexWhere((c) => c.id == contactId);
      if (index >= 0) {
        _contacts[index] = updated;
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

  Future<bool> deleteContact(String contactId) async {
    _isLoading = true;
    _errorMessage = null;
    notifyListeners();

    try {
      await ContactService.deleteContact(contactId);
      _contacts.removeWhere((c) => c.id == contactId);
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

  void clearError() {
    _errorMessage = null;
    notifyListeners();
  }
}
