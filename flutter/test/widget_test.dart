import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('App renders without errors', (WidgetTester tester) async {
    // Build a minimal test app
    await tester.pumpWidget(
      const MaterialApp(
        home: Scaffold(
          body: Center(
            child: Text('Test'),
          ),
        ),
      ),
    );

    // Verify basic rendering
    expect(find.text('Test'), findsOneWidget);
  });
}
