import 'package:timezone/data/latest.dart' as timezone_data;
import 'package:timezone/timezone.dart' as timezone;

void initializeUserTimezoneDatabase() => timezone_data.initializeTimeZones();

DateTime accountTimeNow(String ianaTimezone) => timezone.TZDateTime.from(
  DateTime.now().toUtc(),
  timezone.getLocation(ianaTimezone),
);

DateTime accountTimeFromUtc(DateTime value, String ianaTimezone) =>
    timezone.TZDateTime.from(value.toUtc(), timezone.getLocation(ianaTimezone));

DateTime accountWallTimeToUtc(DateTime wallTime, String ianaTimezone) =>
    _toUtc(wallTime, ianaTimezone);

DateTime _toUtc(DateTime wallTime, String ianaTimezone) {
  final location = timezone.getLocation(ianaTimezone);
  final result = timezone.TZDateTime(
    location,
    wallTime.year,
    wallTime.month,
    wallTime.day,
    wallTime.hour,
    wallTime.minute,
  );
  final roundTrip = timezone.TZDateTime.from(result.toUtc(), location);
  if (roundTrip.year != wallTime.year ||
      roundTrip.month != wallTime.month ||
      roundTrip.day != wallTime.day ||
      roundTrip.hour != wallTime.hour ||
      roundTrip.minute != wallTime.minute) {
    throw FormatException('That local time does not exist in $ianaTimezone.');
  }
  return result.toUtc();
}
