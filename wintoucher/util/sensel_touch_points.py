#!/usr/bin/env python

##########################################################################
# MIT License
#
# Copyright (c) 2013-2017 Sensel, Inc.
#
# Permission is hereby granted, free of charge, to any person obtaining a copy of this
# software and associated documentation files (the "Software"), to deal in the Software
# without restriction, including without limitation the rights to use, copy, modify, merge,
# publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons
# to whom the Software is furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all copies or
# substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED,
# INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR
# PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE
# FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
# OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
# DEALINGS IN THE SOFTWARE.
##########################################################################

import sys
import os
import threading

# Add the app directory to the path so we can import sensel
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import sensel


enter_pressed = False

# Configurable pressure threshold (default 300). Can also be overridden via env var
_DEFAULT_THRESHOLD = 100        
try:
    _DEFAULT_THRESHOLD = int(os.environ.get('SENSEL_PRESSURE_THRESHOLD', _DEFAULT_THRESHOLD))
except Exception:
    _DEFAULT_THRESHOLD = 300

_pressure_threshold = _DEFAULT_THRESHOLD

# Track per-contact pressed state
_contact_id_to_pressed = {}

# Listeners that get notified on rising edge (press detected)
# Signature: callback(contact_id: int, x: float, y: float)
_pressed_listeners = []


def set_pressure_threshold(threshold_value):
    global _pressure_threshold
    try:
        _pressure_threshold = int(threshold_value)
    except Exception:
        # Ignore invalid values and keep current threshold
        pass


def register_pressed_listener(callback):
    if callback and callback not in _pressed_listeners:
        _pressed_listeners.append(callback)


def unregister_pressed_listener(callback):
    if callback in _pressed_listeners:
        _pressed_listeners.remove(callback)


def _emit_pressed(contact_id, x, y):
    for cb in list(_pressed_listeners):
        try:
            cb(contact_id, x, y)
        except Exception:
            # Best-effort: ignore listener errors
            pass


def update_contact_pressed_state(contact):
    """
    Update pressed state for a single contact based on the configured pressure threshold.

    Returns a boolean pressed flag for the contact. Emits a pressed event
    exactly once on the rising edge (when transitioning from not pressed to pressed).
    """
    try:
        contact_id = int(contact.id)
        x = float(contact.x_pos)
        y = float(contact.y_pos)
        total_force = float(contact.total_force)
    except Exception:
        return False

    was_pressed = _contact_id_to_pressed.get(contact_id, False)
    is_pressed = total_force >= float(_pressure_threshold)

    if is_pressed and not was_pressed:
        _contact_id_to_pressed[contact_id] = True
        _emit_pressed(contact_id, x, y)
    elif not is_pressed and was_pressed:
        _contact_id_to_pressed[contact_id] = False
    else:
        # Preserve state
        _contact_id_to_pressed[contact_id] = is_pressed

    return is_pressed


def reset_missing_contacts(current_contact_ids):
    """
    Reset pressed state for contacts that disappeared in the current frame.
    Pass the set of ids that are present in this frame.
    """
    missing_ids = [cid for cid in list(_contact_id_to_pressed.keys()) if cid not in current_contact_ids]
    for cid in missing_ids:
        _contact_id_to_pressed.pop(cid, None)


def wait_for_enter():
    global enter_pressed
    try:
        raw_input("Press Enter to exit...")  # Python 2 compatibility
    except NameError:
        input("Press Enter to exit...")      # Python 3
    enter_pressed = True


def open_sensel():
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
            print("  - Close SenselApp or any other program using the device")
            print("  - Try running as administrator if permissions are required")
        return None
    return handle


def init_frame(handle):
    # Request contact data so we get per-contact id, x, y, total_force
    sensel.setFrameContent(handle, sensel.FRAME_CONTENT_CONTACTS_MASK)
    (error, frame) = sensel.allocateFrameData(handle)
    sensel.startScanning(handle)
    return frame


def scan_frames(handle, frame):
    sensel.readSensor(handle)
    (error, num_frames) = sensel.getNumAvailableFrames(handle)
    for _ in range(num_frames):
        sensel.getFrame(handle, frame)
        print_contacts(frame)


def print_contacts(frame):
    # Each frame may contain 0..N contacts. For each, print id, x, y, total_force.
    if frame.n_contacts == 0:
        return
    points = []
    for index in range(frame.n_contacts):
        contact = frame.contacts[index]
        # The id comes from the device, consistent with example_2_sensel_contacts
        points.append({
            'id': int(contact.id),
            'x': float(contact.x_pos),
            'y': float(contact.y_pos),
            'force': float(contact.total_force)
        })
    # Console output: one line per frame, list of points
    # Format: id,x,y,force space-separated per point
    line_parts = []
    for p in points:
        line_parts.append("id={id} x={x:.2f} y={y:.2f} force={force:.3f}".format(**p))
    print(" | ".join(line_parts))


def close_sensel(handle, frame):
    sensel.freeFrameData(handle, frame)
    sensel.stopScanning(handle)
    sensel.close(handle)


if __name__ == "__main__":
    handle = open_sensel()
    if handle is not None:
        # Not used directly here, but available if needed for scaling
        (error, info) = sensel.getSensorInfo(handle)
        frame = init_frame(handle)

        t = threading.Thread(target=wait_for_enter)
        t.daemon = True
        t.start()
        try:
            while not enter_pressed:
                scan_frames(handle, frame)
        finally:
            close_sensel(handle, frame)


