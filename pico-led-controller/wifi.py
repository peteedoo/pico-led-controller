"""
wifi.py — WiFi connection manager for Raspberry Pi Pico W

Connects to a configured network and provides status info.
If connection fails, optionally starts its own AP for direct access.
"""

import network
import time

# ════════════════════════════════════════════════════════════════════════════
# CONFIGURATION — fill these in, or override via main.py
# ════════════════════════════════════════════════════════════════════════════

SSID      = "YOUR_WIFI_SSID"
PASSWORD  = "YOUR_WIFI_PASSWORD"
TIMEOUT   = 15   # seconds to try connecting
AP_MODE   = False  # if True, start AP instead of connecting on failure
AP_SSID   = "PicoLED"
AP_PASS   = "picopicopico"

# ════════════════════════════════════════════════════════════════════════════

wlan = None


def connect(ssid=None, password=None, timeout=None):
    """
    Connect to WiFi as a station. Returns True on success.
    """
    global wlan

    ssid = ssid or SSID
    password = password or PASSWORD
    timeout = timeout or TIMEOUT

    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)

    # Already connected?
    if wlan.isconnected():
        print("WiFi already connected:", wlan.ifconfig())
        return True

    print(f"Connecting to WiFi: {ssid} ...")
    wlan.connect(ssid, password)

    # Wait for connection
    for i in range(timeout * 2):
        if wlan.isconnected():
            ip, subnet, gateway, dns = wlan.ifconfig()
            print(f"Connected! IP: {ip}")
            return True
        time.sleep(0.5)

    print("WiFi connection failed.")
    return False


def start_ap(ssid=None, password=None):
    """
    Start the Pico as a WiFi access point.
    """
    global wlan

    ssid = ssid or AP_SSID
    password = password or AP_PASS

    wlan = network.WLAN(network.AP_IF)
    wlan.active(True)
    wlan.config(essid=ssid, password=password, authmode=network.AUTH_WPA_WPA2_PSK)

    ip, subnet, gateway, dns = wlan.ifconfig()
    print(f"AP started: {ssid}")
    print(f"  IP: {ip}")
    print(f"  Connect and browse to http://{ip}/")
    return True


def auto_connect(ssid=None, password=None, timeout=None, fallback_ap=False):
    """
    Try to connect to WiFi. If it fails and fallback_ap is True,
    start an access point instead.
    """
    if connect(ssid, password, timeout):
        return True
    if fallback_ap:
        print("Starting AP fallback...")
        return start_ap()
    return False


def disconnect():
    """Disconnect and deactivate WiFi."""
    global wlan
    if wlan:
        wlan.active(False)
        wlan = None


def is_connected():
    """Return True if WiFi is connected."""
    return wlan is not None and wlan.isconnected()


def ip_address():
    """Return current IP address string, or None."""
    if is_connected():
        return wlan.ifconfig()[0]
    return None
