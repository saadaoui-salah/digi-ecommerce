"""Project formats for English.

Django's own ``django.conf.locale.en.formats`` uses ``P`` (12-hour, AM/PM)
for date-times. Overriding these names here keeps every admin date-time on
a 24-hour clock and shows the seconds, which matters for orders placed in
the same minute.
"""

DATE_FORMAT = "N j, Y"
DATETIME_FORMAT = "N j, Y, H:i:s"
TIME_FORMAT = "H:i:s"
USE_24H_TIME = True
