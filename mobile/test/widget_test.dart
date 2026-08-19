import 'package:flutter_test/flutter_test.dart';

import 'package:provider/provider.dart';
import 'package:women_safety_mobile/main.dart';
import 'package:women_safety_mobile/providers/auth_provider.dart';
import 'package:women_safety_mobile/providers/contact_provider.dart';

void main() {
  testWidgets('SafeGuard app can start', (WidgetTester tester) async {
    await tester.pumpWidget(
      MultiProvider(
        providers: [
          ChangeNotifierProvider(create: (_) => AuthProvider()),
          ChangeNotifierProvider(create: (_) => ContactProvider()),
        ],
        child: const SafeGuardApp(),
      ),
    );
    expect(find.byType(SafeGuardApp), findsOneWidget);
    await tester.pump(const Duration(seconds: 3));
    await tester.pump(const Duration(seconds: 1));
  });
}

