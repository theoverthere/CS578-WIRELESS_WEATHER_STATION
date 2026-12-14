package com.example.weatherstationtesting

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCallback
import android.bluetooth.BluetoothGattCharacteristic
import android.bluetooth.BluetoothGattDescriptor
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothProfile
import android.bluetooth.le.BluetoothLeScanner
import android.bluetooth.le.ScanCallback
import android.bluetooth.le.ScanResult
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.text.SimpleDateFormat
import java.util.*

class MainActivity : Activity() {

    companion object {
        private const val DEVICE_NAME = "WeatherStation"

        private val SERVICE_UUID =
            UUID.fromString("a7e10000-6b2c-4d91-8f32-7c1048e291ab")

        private val LIVE_UUID =
            UUID.fromString("a7e10001-6b2c-4d91-8f32-7c1048e291ab")

        private val CCCD_UUID =
            UUID.fromString("00002902-0000-1000-8000-00805f9b34fb")

        private const val PERMISSION_REQUEST = 100
        private const val SCAN_TIME_MS = 15000L
    }

    private lateinit var statusText: TextView
    private lateinit var readingsText: TextView

    private var scanner: BluetoothLeScanner? = null
    private var bluetoothGatt: BluetoothGatt? = null
    private var scanning = false

    private val handler = Handler(Looper.getMainLooper())

    private val stopScanRunnable = Runnable {
        stopScan()
        statusText.text = "WeatherStation not found"
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        val padding = (16 * resources.displayMetrics.density).toInt()

        statusText = TextView(this).apply {
            text = "Ready"
            textSize = 18f
        }

        readingsText = TextView(this).apply {
            text = "No readings yet"
            textSize = 22f
            setPadding(0, padding, 0, padding)
        }

        val scanButton = Button(this).apply {
            text = "Scan and Connect"
            setOnClickListener {
                startBluetooth()
            }
        }

        val layout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(padding, padding, padding, padding)
            addView(statusText)
            addView(readingsText)
            addView(scanButton)
        }

        setContentView(layout)
    }

    private fun setStatus(message: String) {
        runOnUiThread {
            statusText.text = message
        }
    }

    private fun requiredPermissions(): Array<String> {
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            arrayOf(
                Manifest.permission.BLUETOOTH_SCAN,
                Manifest.permission.BLUETOOTH_CONNECT
            )
        } else {
            arrayOf(Manifest.permission.ACCESS_FINE_LOCATION)
        }
    }

    private fun permissionsGranted(): Boolean {
        return requiredPermissions().all {
            checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED
        }
    }

    @SuppressLint("MissingPermission")
    private fun startBluetooth() {
        if (!permissionsGranted()) {
            requestPermissions(
                requiredPermissions(),
                PERMISSION_REQUEST
            )
            return
        }

        val manager =
            getSystemService(Context.BLUETOOTH_SERVICE) as BluetoothManager

        val adapter = manager.adapter

        if (adapter == null) {
            setStatus("Bluetooth is unavailable")
            return
        }

        if (!adapter.isEnabled) {
            setStatus("Enable Bluetooth, then press the button again")
            return
        }

        bluetoothGatt?.close()
        bluetoothGatt = null

        startScan()
    }

    @SuppressLint("MissingPermission")
    private fun startScan() {
        if (scanning) return

        val manager =
            getSystemService(Context.BLUETOOTH_SERVICE) as BluetoothManager

        scanner = manager.adapter.bluetoothLeScanner

        if (scanner == null) {
            setStatus("BLE scanner unavailable")
            return
        }

        scanning = true
        setStatus("Scanning...")

        scanner?.startScan(scanCallback)

        handler.postDelayed(
            stopScanRunnable,
            SCAN_TIME_MS
        )
    }

    @SuppressLint("MissingPermission")
    private fun stopScan() {
        if (!scanning) return

        scanner?.stopScan(scanCallback)
        scanning = false
        handler.removeCallbacks(stopScanRunnable)
    }

    private val scanCallback = object : ScanCallback() {

        @SuppressLint("MissingPermission")
        override fun onScanResult(
            callbackType: Int,
            result: ScanResult
        ) {
            if (!scanning) return

            val device = result.device
            val advertisedName = result.scanRecord?.deviceName
            val actualName = device.name

            val nameMatches =
                advertisedName.equals(DEVICE_NAME, true) ||
                        actualName.equals(DEVICE_NAME, true) ||
                        advertisedName.equals("weather-station", true) ||
                        actualName.equals("weather-station", true)

            val serviceMatches =
                result.scanRecord?.serviceUuids
                    ?.any { it.uuid == SERVICE_UUID } == true

            if (!nameMatches && !serviceMatches) {
                return
            }

            stopScan()
            setStatus("Found device. Connecting...")

            bluetoothGatt = device.connectGatt(
                this@MainActivity,
                false,
                gattCallback
            )
        }

        override fun onScanFailed(errorCode: Int) {
            scanning = false
            setStatus("Scan failed: $errorCode")
        }
    }

    private val gattCallback = object : BluetoothGattCallback() {

        @SuppressLint("MissingPermission")
        override fun onConnectionStateChange(
            gatt: BluetoothGatt,
            status: Int,
            newState: Int
        ) {
            if (status != BluetoothGatt.GATT_SUCCESS) {
                setStatus("Connection error: $status")
                gatt.close()
                return
            }

            if (newState == BluetoothProfile.STATE_CONNECTED) {
                setStatus("Connected. Finding weather service...")
                gatt.discoverServices()

            } else if (newState == BluetoothProfile.STATE_DISCONNECTED) {
                setStatus("Disconnected")
                gatt.close()
            }
        }

        @SuppressLint("MissingPermission")
        override fun onServicesDiscovered(
            gatt: BluetoothGatt,
            status: Int
        ) {
            if (status != BluetoothGatt.GATT_SUCCESS) {
                setStatus("Service discovery failed")
                return
            }

            val service = gatt.getService(SERVICE_UUID)

            if (service == null) {
                setStatus("Weather service not found")
                return
            }

            val characteristic =
                service.getCharacteristic(LIVE_UUID)

            if (characteristic == null) {
                setStatus("Live characteristic not found")
                return
            }

            val enabled =
                gatt.setCharacteristicNotification(
                    characteristic,
                    true
                )

            if (!enabled) {
                setStatus("Could not enable notifications")
                return
            }

            val descriptor =
                characteristic.getDescriptor(CCCD_UUID)

            if (descriptor == null) {
                setStatus("Notification descriptor not found")
                return
            }

            @Suppress("DEPRECATION")
            descriptor.value =
                BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE

            @Suppress("DEPRECATION")
            val started = gatt.writeDescriptor(descriptor)

            if (!started) {
                setStatus("Could not register notifications")
            }
        }

        override fun onDescriptorWrite(
            gatt: BluetoothGatt,
            descriptor: BluetoothGattDescriptor,
            status: Int
        ) {
            if (status == BluetoothGatt.GATT_SUCCESS) {
                setStatus("Receiving weather data...")
            } else {
                setStatus("Notification setup failed: status=$status")
            }
        }

        @Suppress("DEPRECATION")
        override fun onCharacteristicChanged(
            gatt: BluetoothGatt,
            characteristic: BluetoothGattCharacteristic
        ) {
            if (characteristic.uuid == LIVE_UUID) {
                decodePacket(characteristic.value)
            }
        }
    }

    private fun decodePacket(data: ByteArray) {
        if (data.size < 20) {
            setStatus("Received ${data.size} bytes; expected 20")
            return
        }

        val buffer = ByteBuffer
            .wrap(data)
            .order(ByteOrder.LITTLE_ENDIAN)

        val sequence =
            buffer.getShort().toInt() and 0xFFFF

        val timestamp =
            buffer.getInt().toLong() and 0xFFFFFFFFL

        val temperatureC = buffer.getFloat()
        val humidity = buffer.getFloat()

        // Skip the unused pressure field
        buffer.getFloat()

        // Skip flags
        buffer.getShort()

        val temperatureF =
            (temperatureC * 9.0 / 5.0) + 32.0

        val formattedTimestamp = SimpleDateFormat(
            "MM/dd/yyyy hh:mm:ss a",
            Locale.getDefault()
        ).format(Date(timestamp * 1000L))

        val output = String.format(
            Locale.US,
            "Temperature: %.1f °F\n" +
                    "Humidity: %.1f %%\n" +
                    "Sequence: %d\n" +
                    "Last reading: %s",
            temperatureF,
            humidity,
            sequence,
            formattedTimestamp
        )

        runOnUiThread {
            statusText.text = "Connected"
            readingsText.text = output
        }
    }

    override fun onRequestPermissionsResult(
        requestCode: Int,
        permissions: Array<out String>,
        grantResults: IntArray
    ) {
        super.onRequestPermissionsResult(
            requestCode,
            permissions,
            grantResults
        )

        if (requestCode == PERMISSION_REQUEST) {
            val granted =
                grantResults.isNotEmpty() &&
                        grantResults.all {
                            it == PackageManager.PERMISSION_GRANTED
                        }

            if (granted) {
                startBluetooth()
            } else {
                setStatus("Bluetooth permission denied")
            }
        }
    }

    @SuppressLint("MissingPermission")
    override fun onDestroy() {
        stopScan()
        bluetoothGatt?.close()
        super.onDestroy()
    }
}