import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:women_safety_mobile/models/sos_event.dart';
import 'package:women_safety_mobile/providers/sos_provider.dart';
import 'package:women_safety_mobile/screens/dashboard/emergency_dashboard_screen.dart';

void main() {
  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  group('Stage 7: Emergency Dashboard & Models Tests', () {
    test('1. SosHistoryItem parses JSON correctly', () {
      final json = {
        'id': 'test-event-123',
        'event_id': 'test-event-123',
        'status': 'CANCELLED',
        'activated_at': '2026-09-05T10:00:00Z',
        'cancelled_at': '2026-09-05T10:05:30Z',
        'duration_seconds': 330,
        'latitude': 12.9716,
        'longitude': 77.5946,
        'location_count': 5,
        'evidence_count': 1,
        'video_notification_sent': true,
      };

      final item = SosHistoryItem.fromJson(json);
      expect(item.id, 'test-event-123');
      expect(item.status, 'CANCELLED');
      expect(item.isActive, false);
      expect(item.durationFormatted, '5m 30s');
      expect(item.locationCount, 5);
      expect(item.evidenceCount, 1);
      expect(item.videoNotificationSent, true);
    });

    test('2. SosTimelineItem parses JSON correctly', () {
      final json = {
        'type': 'SOS_ACTIVATED',
        'title': 'Emergency SOS Triggered',
        'description': 'SOS session started at coordinates (12.9716, 77.5946)',
        'timestamp': '2026-09-05T10:00:00Z',
        'data': {
          'latitude': 12.9716,
          'longitude': 77.5946,
        }
      };

      final item = SosTimelineItem.fromJson(json);
      expect(item.type, 'SOS_ACTIVATED');
      expect(item.title, 'Emergency SOS Triggered');
      expect(item.data['latitude'], 12.9716);
    });

    test('3. SosNotificationLog parses JSON correctly and masks phone', () {
      final json = {
        'id': 'log-1',
        'notification_type': 'emergency',
        'provider': 'DemoWhatsAppDeepLinkProvider',
        'status': 'prepared',
        'auto_delivered': false,
        'recipient_name': 'Emergency Contact',
        'recipient_phone': '+91 98*** **210',
        'attempted_at': '2026-09-05T10:00:02Z',
      };

      final log = SosNotificationLog.fromJson(json);
      expect(log.id, 'log-1');
      expect(log.provider, 'DemoWhatsAppDeepLinkProvider');
      expect(log.status, 'prepared');
      expect(log.autoDelivered, false);
      expect(log.recipientPhone, '+91 98*** **210');
    });

    testWidgets('4. EmergencyDashboardScreen renders tabs and handles navigation', (tester) async {
      final sosProvider = SosProvider();

      await tester.pumpWidget(
        MaterialApp(
          home: ChangeNotifierProvider<SosProvider>.value(
            value: sosProvider,
            child: const EmergencyDashboardScreen(),
          ),
        ),
      );

      await tester.pump(const Duration(milliseconds: 100));

      expect(find.text('Emergency Dashboard'), findsOneWidget);
      expect(find.text('Active SOS'), findsOneWidget);
      expect(find.text('SOS History'), findsOneWidget);

      // Default active tab shows idle safe state when no active emergency
      expect(find.text('No Active Emergency'), findsOneWidget);
      expect(find.byIcon(Icons.shield_outlined), findsOneWidget);

      // Tap SOS History tab
      await tester.tap(find.text('SOS History'));
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 600));

      expect(find.text('Filter: '), findsOneWidget);
      expect(find.text('All'), findsOneWidget);
      expect(find.text('Active'), findsOneWidget);
      expect(find.text('Resolved'), findsOneWidget);
    });
  });
}


