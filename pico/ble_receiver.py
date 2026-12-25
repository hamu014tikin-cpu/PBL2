"""BLE RSSI detector and standalone experiment for Pico 2 W (MicroPython).

Run from Thonny without replacing the existing e-Paper main.py.
"""

TARGET_NAME = b"M5_BEACON_01"
_IRQ_SCAN_RESULT = 5

N = 10                 # Moving average: last 10 received samples
RSSI_MAX = 0
RSSI_MIN = -100
THRESHOLD = -92        # dBm (inclusive)
EXIT_TIME = 15000      # ms
ABSENCE_TIME = 30000   # ms without a strong signal, including startup
MAX_RX_GAP = 3000      # ms; provisional maximum gap between packets


def get_name(payload):
    """Return the local name from a valid BLE advertising payload."""
    i = 0
    while i < len(payload):
        length = payload[i]
        if length == 0 or i + length + 1 > len(payload):
            break
        end = i + length + 1
        ad_type = payload[i + 1]
        if ad_type == 0x09 or ad_type == 0x08:
            return bytes(payload[i + 2:end])
        i = end
    return None


class PresenceDetector:
    """Track received samples; an absent packet is not a weak measurement."""

    def __init__(self, ticks_diff, started_at=0):
        self.ticks_diff = ticks_diff
        self.status = None
        self.last_strong = started_at
        self.unavailable = False
        self.weak_since = None
        self.last_rx = None
        self.rssi_list = []

    def _leave(self):
        self.status = "不在"
        self.weak_since = None
        self.unavailable = False

    def status_at(self, now):
        """Presence in the staff room only, independent of the Web location."""
        if self.status != "不在" and self.ticks_diff(now, self.last_strong) >= ABSENCE_TIME:
            self._leave()
        return self.status

    def toggle_unavailable(self, now):
        """The teacher can pause visits for this stay only."""
        if self.status_at(now) == "在室中":
            self.unavailable = not self.unavailable

    def update(self, rssi, now):
        """Return (moving_average, event, status_changed)."""
        self.rssi_list.append(rssi)
        if len(self.rssi_list) > N:
            self.rssi_list.pop(0)
        average = sum(self.rssi_list) / len(self.rssi_list)

        previous_status = self.status_at(now)
        event = self.observe(rssi, now)
        return average, event, self.status_at(now) != previous_status

    def observe(self, rssi, now):
        """Classify one sample without the standalone plotter's averaging."""
        # A return after a long gap must clear manual mode even if no screen
        # updates ran during the gap (e.g. menu, sleep or full refresh).
        self.status_at(now)
        if self.last_rx is not None:
            if self.ticks_diff(now, self.last_rx) > MAX_RX_GAP:
                self.weak_since = None
        self.last_rx = now

        event = None

        if rssi <= THRESHOLD:
            if self.status != "不在":
                if self.weak_since is None:
                    self.weak_since = now
                    event = "weak_started"
                if self.ticks_diff(now, self.weak_since) >= EXIT_TIME:
                    self._leave()
        else:
            if self.weak_since is not None:
                event = "weak_cancelled"
            self.weak_since = None
            self.last_strong = now
            self.status = "在室中"

        return event


class BeaconScanner:
    """Keep receiving while the main loop is busy refreshing the panel."""

    def __init__(self, ble, clock):
        self.ble = ble
        self.clock = clock
        self.detector = PresenceDetector(clock.ticks_diff, clock.ticks_ms())

    def start(self):
        self.ble.active(True)
        self.ble.irq(self._irq)
        # Continuous passive scan, 30 ms window per 100 ms for Wi-Fi coexistence.
        self.ble.gap_scan(0, 100000, 30000, False)

    def _irq(self, event, data):
        if event != _IRQ_SCAN_RESULT:
            return
        _, _, _, rssi, payload = data
        if get_name(payload) == TARGET_NAME:
            self.detector.observe(rssi, self.clock.ticks_ms())

    def label(self):
        status = self.detector.status_at(self.clock.ticks_ms())
        if status == "在室中" and self.detector.unavailable:
            return "応答不可"
        return status or "判定中"

    def toggle_unavailable(self):
        self.detector.toggle_unavailable(self.clock.ticks_ms())

    def stop(self):
        self.ble.irq(None)
        self.ble.gap_scan(None)
        self.ble.active(False)


def run():
    import bluetooth
    import time

    detector = PresenceDetector(time.ticks_diff, time.ticks_ms())
    ble = bluetooth.BLE()
    ble.active(True)

    def bt_irq(event, data):
        if event != _IRQ_SCAN_RESULT:
            return
        addr_type, addr, adv_type, rssi, adv_data = data
        if get_name(adv_data) != TARGET_NAME:
            return

        average, notice, _ = detector.update(rssi, time.ticks_ms())
        if notice == "weak_started":
            print("【退出判定開始】電波強度低下")
        elif notice == "weak_cancelled":
            print("【退出判定解除】電波強度回復")

        # Keep these labels unchanged for the Thonny Plotter.
        print(
            "RSSI:", rssi,
            "Average:", round(average, 2),
            "MAX:", RSSI_MAX,
            "MIN:", RSSI_MIN,
            "Threshold:", THRESHOLD,
        )

    ble.irq(bt_irq)
    print("BLE scanner started")
    # Continuous passive scan, 100 ms interval/window (microseconds).
    ble.gap_scan(0, 100000, 100000, False)
    shown = None
    try:
        while True:
            status = detector.status_at(time.ticks_ms())
            if status != shown:
                print("【教員室】" + status)
                shown = status
            time.sleep_ms(100)
    except KeyboardInterrupt:
        pass
    finally:
        ble.gap_scan(None)
        ble.active(False)


if __name__ == "__main__":
    run()
