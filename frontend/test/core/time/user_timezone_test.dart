import 'package:ahead/core/time/user_timezone.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  setUpAll(initializeUserTimezoneDatabase);

  test('converts account-local wall time to and from UTC', () {
    final utc = accountWallTimeToUtc(
      DateTime(2035, 1, 3, 15, 30),
      'Asia/Kolkata',
    );
    expect(utc, DateTime.utc(2035, 1, 3, 10));
    final accountTime = accountTimeFromUtc(utc, 'Asia/Kolkata');
    expect(accountTime.hour, 15);
    expect(accountTime.minute, 30);
  });

  test('rejects a nonexistent local time during a daylight-saving gap', () {
    expect(
      () => accountWallTimeToUtc(
        DateTime(2024, 3, 10, 2, 30),
        'America/New_York',
      ),
      throwsFormatException,
    );
  });
}
