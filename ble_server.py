import dbus
import dbus.service
import dbus.mainloop.glib

from gi.repository import GLib

from ble_config import (
    DEVICE_NAME,
    WEATHER_SERVICE_UUID,
    LIVE_WEATHER_UUID,
    REPORT_REQUEST_UUID,
    REPORT_RESPONSE_UUID,
    UPDATE_INTERVAL
)

from mock_sensors import read_sensors
from packet import serialize_packet

#define bluez interfaces
BLUEZ_SERVICE_NAME = "org.bluez"
DBUS_OM_IFACE = "org.freedesktop.DBus.ObjectManager"
DBUS_PROP_IFACE = "org.freedesktop.DBus.Properties"
GATT_MANAGER_IFACE = "org.bluez.GattManager1"
GATT_SERVICE_IFACE = "org.bluez.GattService1"
GATT_CHRC_IFACE = "org.bluez.GattCharacteristic1"
LE_ADVERTISING_MANAGER_IFACE = "org.bluez.LEAdvertisingManager1"
LE_ADVERTISEMENT_IFACE = "org.bluez.LEAdvertisement1"

#define object paths
APP_PATH = "/com/weatherstation"
SERVICE_PATH = APP_PATH + "/service0"
ADVERTISEMENT_PATH = APP_PATH + "/advertisement0"

#set up the GATT hierarchy
class Application(dbus.service.Object):
    def __init__(self, bus):
        self.path = APP_PATH
        self.services = []
        super().__init__(bus, self.path)

    def get_path(self):
        return dbus.ObjectPath(self.path)

    def add_service(self, service):
        self.services.append(service)

    @dbus.service.method(
        DBUS_OM_IFACE,
        out_signature="a{oa{sa{sv}}}"
    )
    def GetManagedObjects(self):
        objects = {}

        for service in self.services:
            objects[service.get_path()] = service.get_properties()

            for characteristic in service.get_characteristics():
                objects[characteristic.get_path()] = (
                    characteristic.get_properties()
                )
        return objects

#define a GATT service
class Service(dbus.service.Object):
    def __init__(self, bus, index, uuid, primary):
        self.path = APP_PATH + "/service" + str(index)
        self.bus = bus
        self.uuid = uuid
        self.primary = primary
        self.characteristics = []

        super().__init__(bus, self.path)

    def get_path(self):
        return dbus.ObjectPath(self.path)

    def add_characteristic(self, characteristic):
        self.characteristics.append(characteristic)

    def get_characteristics(self):
        return self.characteristics

    def get_properties(self):
        return {
            GATT_SERVICE_IFACE: {
                "UUID": self.uuid,
                "Primary": self.primary,
                "Characteristics": dbus.Array(
                    [chrc.get_path()
                     for chrc in self.characteristics],
                    signature="o"
                )
            }
        }

    @dbus.service.method(
        DBUS_PROP_IFACE,
        in_signature="s",
        out_signature="a{sv}"
    )
    def GetAll(self, interface):
        if interface != GATT_SERVICE_IFACE:
            raise dbus.exceptions.DBusException(
                "Invalid interface",
                name="org.freedesktop.DBus.Error.InvalidArgs"
            )

        return self.get_properties()[GATT_SERVICE_IFACE]

#define common GATT operations
class Characteristic(dbus.service.Object):
    def __init__(self, bus, index, uuid, flags, service):
        self.path = service.path + "/char" + str(index)
        self.bus = bus
        self.uuid = uuid
        self.flags = flags
        self.service = service

        super().__init__(bus, self.path)

    def get_path(self):
        return dbus.ObjectPath(self.path)

    def get_properties(self):
        return {
            GATT_CHRC_IFACE: {
                "UUID": self.uuid,
                "Service": self.service.get_path(),
                "Flags": dbus.Array(
                    self.flags,
                    signature="s"
                )
            }
        }

    @dbus.service.method(
        DBUS_PROP_IFACE,
        in_signature="s",
        out_signature="a{sv}"
    )
    def GetAll(self, interface):
        if interface != GATT_CHRC_IFACE:
            raise dbus.exceptions.DBusException(
                "Invalid interface",
                name="org.freedesktop.DBus.Error.InvalidArgs"
            )

        return self.get_properties()[GATT_CHRC_IFACE]

    @dbus.service.method(
        GATT_CHRC_IFACE,
        in_signature="a{sv}",
        out_signature="ay"
    )
    def ReadValue(self, options) -> dbus.Array:
        raise dbus.exceptions.DBusException(
            "Read not supported",
            name="org.bluez.Error.NotSupported"
        )

    @dbus.service.method(
        GATT_CHRC_IFACE,
        in_signature="aya{sv}"
    )
    def WriteValue(self, value, options) -> None:
        raise dbus.exceptions.DBusException(
            "Write not supported",
            name="org.bluez.Error.NotSupported"
        )

    @dbus.service.method(GATT_CHRC_IFACE)
    def StartNotify(self) -> None:
        raise dbus.exceptions.DBusException(
            "Notifications not supported",
            name="org.bluez.Error.NotSupported"
        )

    @dbus.service.method(GATT_CHRC_IFACE)
    def StopNotify(self) -> None:
        raise dbus.exceptions.DBusException(
            "Notifications not supported",
            name="org.bluez.Error.NotSupported"
        )

    @dbus.service.signal(
        DBUS_PROP_IFACE,
        signature="sa{sv}as"
    )
    def PropertiesChanged(self, interface, changed, invalidated):
        pass

#handle live weather data
class LiveWeatherCharacteristic(Characteristic):
    def __init__(self, bus, index, service):
        super().__init__(
            bus,
            index,
            LIVE_WEATHER_UUID,
            ["read", "notify"],
            service
        )

        self.notifying = False
        self.sequence = 0
        self.timer_id = None
        self.value = self.generate_packet()

    def generate_packet(self):
        weather = read_sensors()

        packet = serialize_packet(
            sequence=self.sequence,
            timestamp=weather["timestamp"],
            temperature=weather["temperature"],
            humidity=weather["humidity"],
            pressure=weather["pressure"]
        )

        self.sequence = (self.sequence + 1) % 65536

        return dbus.Array(
            [dbus.Byte(byte) for byte in packet],
            signature="y"
        )

    @dbus.service.method(
        GATT_CHRC_IFACE,
        in_signature="a{sv}",
        out_signature="ay"
    )
    def ReadValue(self, options) -> dbus.Array:
        offset = int(options.get("offset", 0))

        if offset > len(self.value):
            raise dbus.exceptions.DBusException(
                "Invalid offset",
                name="org.bluez.Error.InvalidOffset"
            )

        return dbus.Array(
            self.value[offset:],
            signature="y"
        )

    def send_notification(self):
        if not self.notifying:
            self.timer_id = None
            return False

        self.value = self.generate_packet()

        self.PropertiesChanged(
            GATT_CHRC_IFACE,
            {"Value": self.value},
            []
        )

        return True

    @dbus.service.method(GATT_CHRC_IFACE)
    def StartNotify(self) -> None:
        if self.notifying:
            return

        self.notifying = True

        self.timer_id = GLib.timeout_add(
            int(UPDATE_INTERVAL * 1000),
            self.send_notification
        )

    @dbus.service.method(GATT_CHRC_IFACE)
    def StopNotify(self) -> None:
        self.notifying = False

        if self.timer_id is not None:
            GLib.source_remove(self.timer_id)
            self.timer_id = None

#return historical reports
class ReportResponseCharacteristic(Characteristic):
    def __init__(self, bus, index, service):
        super().__init__(
            bus,
            index,
            REPORT_RESPONSE_UUID,
            ["read", "notify"],
            service
        )

        self.notifying = False
        self.value = dbus.Array([], signature="y")

    @dbus.service.method(
        GATT_CHRC_IFACE,
        in_signature="a{sv}",
        out_signature="ay"
    )
    def ReadValue(self, options) -> dbus.Array:
        offset = int(options.get("offset", 0))
        if offset > len(self.value):
            raise dbus.exceptions.DBusException(
                "Invalid offset",
                name="org.bluez.Error.InvalidOffset"
            )

        return dbus.Array(self.value[offset:], signature="y")

    @dbus.service.method(GATT_CHRC_IFACE)
    def StartNotify(self) -> None:
        self.notifying = True

    @dbus.service.method(GATT_CHRC_IFACE)
    def StopNotify(self) -> None:
        self.notifying = False

    def send_report(self, report):
        self.value = dbus.Array(
            [dbus.Byte(byte) for byte in report],
            signature="y"
        )
        if self.notifying:
            self.PropertiesChanged(
                GATT_CHRC_IFACE,
                {"Value": self.value},
                []
            )

#accept historical report requests
class ReportRequestCharacteristic(Characteristic):
    def __init__(self, bus, index, service, response_characteristic):
        super().__init__(
            bus,
            index,
            REPORT_REQUEST_UUID,
            ["write"],
            service
        )

        self.response_characteristic = response_characteristic

    @dbus.service.method(
        GATT_CHRC_IFACE,
        in_signature="aya{sv}"
    )
    def WriteValue(self, value, options) -> None:
        request = bytes(value)
        print("Report request:", request)

        if request == b"DAILY":
            report = b"Mock daily report"
        else:
            report = b"Invalid request"

        self.response_characteristic.send_report(report)

#advertise a BLE device
class Advertisement(dbus.service.Object):
    def __init__(self, bus):
        self.path = ADVERTISEMENT_PATH
        self.ad_type = "peripheral"
        self.service_uuids = [WEATHER_SERVICE_UUID]
        self.local_name = DEVICE_NAME

        super().__init__(bus, self.path)

    def get_path(self):
        return dbus.ObjectPath(self.path)

    def get_properties(self):
        return {
            LE_ADVERTISEMENT_IFACE: {
                "Type": self.ad_type,
                "ServiceUUIDs": dbus.Array(
                    self.service_uuids,
                    signature="s"
                ),
                "LocalName": self.local_name
            }
        }

    @dbus.service.method(
        DBUS_PROP_IFACE,
        in_signature="s",
        out_signature="a{sv}"
    )
    def GetAll(self, interface):
        if interface != LE_ADVERTISEMENT_IFACE:
            raise dbus.exceptions.DBusException(
                "Invalid interface",
                name="org.freedesktop.DBus.Error.InvalidArgs"
            )

        return self.get_properties()[LE_ADVERTISEMENT_IFACE]

    @dbus.service.method(LE_ADVERTISEMENT_IFACE)
    def Release(self) -> None:
        print("Advertisement released")

#locate a compatible bluetooth adapter
def find_adapter(bus):
    object_manager = dbus.Interface(
        bus.get_object(BLUEZ_SERVICE_NAME, "/"),
        DBUS_OM_IFACE
    )

    objects = object_manager.GetManagedObjects()

    for path, interfaces in objects.items():
        if (
            GATT_MANAGER_IFACE in interfaces
            and LE_ADVERTISING_MANAGER_IFACE in interfaces
        ):
            return path

    return None

#server initialization function - assemble and register everything
def run_ble_server():
    dbus.mainloop.glib.DBusGMainLoop(
        set_as_default=True
    )
    bus = dbus.SystemBus()
    adapter = find_adapter(bus)
    if adapter is None:
        print("Compatible Bluetooth adapter not found")
        return
    print("Bluetooth adapter:", adapter)

    #access bluetooth adapter interfaces
    adapter_object = bus.get_object(
        BLUEZ_SERVICE_NAME,
        adapter
    )
    gatt_manager = dbus.Interface(
        adapter_object,
        GATT_MANAGER_IFACE
    )
    advertising_manager = dbus.Interface(
        adapter_object,
        LE_ADVERTISING_MANAGER_IFACE
    )

    #instantiate application and service
    app = Application(bus)
    weather_service = Service(
        bus,
        0,
        WEATHER_SERVICE_UUID,
        True
    )

    #instantiate characteristics
    live_weather = LiveWeatherCharacteristic(
        bus,
        0,
        weather_service
    )
    report_response = ReportResponseCharacteristic(
        bus,
        2,
        weather_service
    )
    report_request = ReportRequestCharacteristic(
        bus,
        1,
        weather_service,
        report_response
    )

    #assemble the GATT hierarchy
    weather_service.add_characteristic(live_weather)
    weather_service.add_characteristic(report_request)
    weather_service.add_characteristic(report_response)
    app.add_service(weather_service)

    #instantiate advertisement
    advertisement = Advertisement(bus)

    #create GLib main loop
    mainloop = GLib.MainLoop()

    #registration callbacks
    def advertisement_registered():
        print("Advertisement registered")
        print("Weather station is ready")
    def advertisement_error(error):
        print("Advertisement registration failed:", error)
        mainloop.quit()
    def application_registered():
        print("GATT application registered")
        advertising_manager.RegisterAdvertisement(
            advertisement.get_path(),
            {},
            reply_handler=advertisement_registered,
            error_handler=advertisement_error
        )
    def application_error(error):
        print("GATT application registration failed:", error)
        mainloop.quit()

    #register GATT application
    print("Registering GATT application...")
    gatt_manager.RegisterApplication(
        app.get_path(),
        {},
        reply_handler=application_registered,
        error_handler=application_error
    )

    #start GLib event loop
    try:
        mainloop.run()
    except KeyboardInterrupt:
        print("\nStopping weather station...")
        mainloop.quit()