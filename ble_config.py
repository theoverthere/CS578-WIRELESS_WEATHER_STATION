import os

#bluetooth device name
DEVICE_NAME = "WeatherStation" 

#weather station service
WEATHER_SERVICE_UUID = "a7e10000-6b2c-4d91-8f32-7c1048e291ab"

#live weather data characteristic
LIVE_WEATHER_UUID = "a7e10001-6b2c-4d91-8f32-7c1048e291ab"

#historical report request characteristic
REPORT_REQUEST_UUID = "a7e10002-6b2c-4d91-8f32-7c1048e291ab"

#historical report response characteristic
REPORT_RESPONSE_UUID = "a7e10003-6b2c-4d91-8f32-7c1048e291ab"

#weather packet update interval in seconds
UPDATE_INTERVAL = float(os.environ.get("WEATHER_INTERVAL", 10))
