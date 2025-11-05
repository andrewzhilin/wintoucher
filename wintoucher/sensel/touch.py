import time
from . import sensel
from ctypes import (
    Array,
    FormatError,
    Structure,
    byref,
    c_int,
    c_int32,
    c_uint32,
    c_uint64,
    c_float,
    windll,
)
from ctypes.wintypes import DWORD, HANDLE, HWND, POINT, RECT
from dataclasses import dataclass, field, fields
from threading import Lock, Thread
import sys
import os

enter_pressed = False

# Constants
TOUCH_FEEDBACK_DEFAULT = 0x00000001
MAX_TOUCHES = 256
DEFAULT_THRESHOLD = 0.2

# Pointer Flags
POINTER_FLAG_NEW = 0x00000001
POINTER_FLAG_INRANGE = 0x00000002
POINTER_FLAG_DOWN = 0x00010000
POINTER_FLAG_UPDATE = 0x00020000

# Define touch states
DOWN_STATE = POINTER_FLAG_NEW | POINTER_FLAG_INRANGE | POINTER_FLAG_DOWN
UPDATE_STATE = POINTER_FLAG_UPDATE | POINTER_FLAG_INRANGE

@dataclass
class POINTER_INFO(Structure):
    pointerType: c_uint32
    pointerId: c_uint32
    frameId: c_uint32
    pointerFlags: c_int
    sourceDevice: HANDLE
    hwndTarget: HWND
    ptPixelLocation: POINT
    ptHimetricLocation: POINT
    ptPixelLocationRaw: POINT
    ptHimetricLocationRaw: POINT
    dwTime: DWORD
    historyCount: c_uint32
    inputData: c_int32
    dwKeyStates: DWORD
    PerformanceCount: c_uint64
    ButtonChangeType: c_int

@dataclass
class POINTER_CONTACT(Structure):
    id: c_int
    x_pos: c_float
    y_pos: c_float
    total_force: c_float

@dataclass
class SENSOR_FRAME(Structure):
    n_contacts: c_int
    contacts: Array[POINTER_CONTACT]

@dataclass
class TouchItem:
    id: int
    x: float
    y: float
    force: float

@dataclass
class SenselTouchManager:
    handle: HANDLE = None
    frame: SENSOR_FRAME = field(default=None)

    def __post_init__(self):
        self.touches = [None] * MAX_TOUCHES
        self.handle = self.open_sensel()
        if self.handle is not None:
            # Not used directly here, but available if needed for scaling
            (error, info) = sensel.getSensorInfo(self.handle)
            self.frame = self.init_frame(self.handle)
            t = Thread(target=self.wait_for_enter)
            t.daemon = True
            t.start()

    def open_sensel(self):
        (error, device_list) = sensel.getDeviceList()
        if error != 0:
            print("Error getting device list: " + str(error))
            return None
        if device_list.num_devices == 0:
            print("No Sensel devices found.")
            return None
        (error, handle) = sensel.openDeviceByID(device_list.devices[0].idx)
        if error != 0:
            print("Error opening device: " + str(error))
            if error == 5:
                print("ERROR 5 (Access Denied): The device may be in use by another application.")
                print("  - Close SenselApp or any other program using the device")
                print("  - Try running as administrator if permissions are required")
            return None
        return handle

    def init_frame(self, handle):
        # Request contact data so we get per-contact id, x, y, total_force
        sensel.setFrameContent(handle, sensel.FRAME_CONTENT_CONTACTS_MASK)
        (error, frame) = sensel.allocateFrameData(handle)
        if error != 0:
            print("Error allocating frame data: " + str(error))
            return None
        sensel.startScanning(handle)
        return frame

    def wait_for_enter(self):
        global enter_pressed
        try:
            input("Press Enter to exit...")
        except NameError:
            pass
        enter_pressed = True

    def process_touch_events(self):
        while not enter_pressed:
            self.scan_frames()
            time.sleep(0.01)

    def send_touch_down_event(self, touch_item):
        pointer_info = POINTER_INFO()
        pointer_info.pointerType = sensel.POINTERTYPE_TOUCH  # Ensure this matches Windows API expectations
        pointer_info.pointerId = touch_item.id
        pointer_info.ptPixelLocation.x = int(touch_item.x * 1920)
        pointer_info.ptPixelLocation.y = int(touch_item.y * 1080)

        if self.touches[touch_item.id] is None:
            # New touch event
            pointer_info.pointerFlags = DOWN_STATE
        else:
            # Updated touch event
            pointer_info.pointerFlags = UPDATE_STATE

        # Inject the touch input into the Windows system
        windll.user32.InjectTouchInput(byref(pointer_info))

    def send_touch_up_event(self, contact):
        pointer_info = POINTER_INFO()
        pointer_info.pointerType = sensel.POINTERTYPE_TOUCH  # Ensure this matches Windows API expectations
        pointer_info.pointerId = contact.id
        pointer_info.ptPixelLocation.x = int(contact.x_pos * 1920)
        pointer_info.ptPixelLocation.y = int(contact.y_pos * 1080)
        pointer_info.pointerFlags = POINTER_FLAG_UPDATE | POINTER_FLAG_INRANGE

        # Inject the touch input into the Windows system
        windll.user32.InjectTouchInput(byref(pointer_info))

    def scan_frames(self):
        sensel.readSensor(self.handle)
        (error, num_frames) = sensel.getNumAvailableFrames(self.handle)
        for _ in range(num_frames):
            sensel.getFrame(self.handle, self.frame)
            self.print_contacts(self.frame)

    def print_contacts(self, frame):
        if frame.n_contacts == 0:
            return
        points = []
        for index in range(frame.n_contacts):
            contact = frame.contacts[index]
            touch_id = int(contact.id)
            # Only process valid touch IDs
            if 0 <= touch_id < MAX_TOUCHES and float(contact.total_force) >= DEFAULT_THRESHOLD:
                points.append(TouchItem(
                    id=touch_id,
                    x=float(contact.x_pos),
                    y=float(contact.y_pos),
                    force=float(contact.total_force)
                ))
        for p in points:
            print(f"id={p.id} x={p.x:.2f} y={p.y:.2f} force={p.force:.3f}")
            self.press(p.id, int(p.x * 1920), int(p.y * 1080))

    def press(self, touch_id, x, y):
        if touch_id >= MAX_TOUCHES:
            raise ValueError("Touch ID out of range")
        # Process the touch event here
        print(f"Processing touch: id={touch_id}, x={x}, y={y}")

    def close_sensel(self):
        sensel.freeFrameData(self.handle, self.frame)
        sensel.stopScanning(self.handle)
        sensel.close(self.handle)

if __name__ == "__main__":
    manager = SenselTouchManager()
    try:
        while not enter_pressed:
            manager.process_touch_events()
            time.sleep(0.05)
    finally:
        if manager.handle is not None:
            manager.close_sensel()