import contextlib
import ctypes
import glob
import os
import select
import sys
import time

if os.name == "nt":
    import msvcrt
    import winreg
    from ctypes import wintypes
else:
    import termios
    import tty

DEFAULT_BAUD = 115200
MACOS_PATTERNS = (
    "/dev/cu.usbmodem*",
    "/dev/cu.usbserial*",
    "/dev/cu.SLAB_USBtoUART*",
    "/dev/cu.wchusbserial*",
)
LINUX_PATTERNS = (
    "/dev/ttyACM*",
    "/dev/ttyUSB*",
)
WINDOWS_CDC_HINTS = ("usbser", "cdc")
WINDOWS_USB_HINTS = ("vcp", "silabser", "ch340", "ftdi", "prolific")
WINDOWS_SKIP_HINTS = ("bthmodem", "bluetooth")
WRITE_TIMEOUT_SECONDS = 1.0

if os.name == "nt":
    GENERIC_READ = 0x80000000
    GENERIC_WRITE = 0x40000000
    OPEN_EXISTING = 3
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
    PURGE_RXCLEAR = 0x0008
    PURGE_TXCLEAR = 0x0004
    DCB_FLAGS_8N1_DTR = 0x00000011
    SETDTR = 5
    CLRRTS = 4
    STD_OUTPUT_HANDLE = wintypes.DWORD(-11 & 0xFFFFFFFF)
    ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004

    class DCB(ctypes.Structure):
        _fields_ = [
            ("DCBlength", wintypes.DWORD),
            ("BaudRate", wintypes.DWORD),
            ("flags", wintypes.DWORD),
            ("wReserved", wintypes.WORD),
            ("XonLim", wintypes.WORD),
            ("XoffLim", wintypes.WORD),
            ("ByteSize", wintypes.BYTE),
            ("Parity", wintypes.BYTE),
            ("StopBits", wintypes.BYTE),
            ("XonChar", ctypes.c_char),
            ("XoffChar", ctypes.c_char),
            ("ErrorChar", ctypes.c_char),
            ("EofChar", ctypes.c_char),
            ("EvtChar", ctypes.c_char),
            ("wReserved1", wintypes.WORD),
        ]

    class COMMTIMEOUTS(ctypes.Structure):
        _fields_ = [
            ("ReadIntervalTimeout", wintypes.DWORD),
            ("ReadTotalTimeoutMultiplier", wintypes.DWORD),
            ("ReadTotalTimeoutConstant", wintypes.DWORD),
            ("WriteTotalTimeoutMultiplier", wintypes.DWORD),
            ("WriteTotalTimeoutConstant", wintypes.DWORD),
        ]

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.GetStdHandle.argtypes = [wintypes.DWORD]
    _kernel32.GetStdHandle.restype = wintypes.HANDLE
    _kernel32.GetConsoleMode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    _kernel32.GetConsoleMode.restype = wintypes.BOOL
    _kernel32.SetConsoleMode.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    _kernel32.SetConsoleMode.restype = wintypes.BOOL
    _kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    _kernel32.CreateFileW.restype = wintypes.HANDLE
    _kernel32.GetCommState.argtypes = [wintypes.HANDLE, ctypes.POINTER(DCB)]
    _kernel32.GetCommState.restype = wintypes.BOOL
    _kernel32.SetCommState.argtypes = [wintypes.HANDLE, ctypes.POINTER(DCB)]
    _kernel32.SetCommState.restype = wintypes.BOOL
    _kernel32.SetCommTimeouts.argtypes = [wintypes.HANDLE, ctypes.POINTER(COMMTIMEOUTS)]
    _kernel32.SetCommTimeouts.restype = wintypes.BOOL
    _kernel32.EscapeCommFunction.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    _kernel32.EscapeCommFunction.restype = wintypes.BOOL
    _kernel32.ReadFile.argtypes = [
        wintypes.HANDLE,
        wintypes.LPVOID,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        wintypes.LPVOID,
    ]
    _kernel32.ReadFile.restype = wintypes.BOOL
    _kernel32.WriteFile.argtypes = [
        wintypes.HANDLE,
        wintypes.LPCVOID,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        wintypes.LPVOID,
    ]
    _kernel32.WriteFile.restype = wintypes.BOOL
    _kernel32.PurgeComm.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    _kernel32.PurgeComm.restype = wintypes.BOOL
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.CloseHandle.restype = wintypes.BOOL


def configure_console():
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            with contextlib.suppress(OSError, ValueError):
                reconfigure(encoding="utf-8", errors="replace")
    if os.name != "nt":
        return
    with contextlib.suppress(AttributeError, OSError):
        handle = _kernel32.GetStdHandle(STD_OUTPUT_HANDLE)
        if handle and handle != INVALID_HANDLE_VALUE:
            mode = wintypes.DWORD()
            if _kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
                _kernel32.SetConsoleMode(handle, mode.value | ENABLE_VIRTUAL_TERMINAL_PROCESSING)


def windows_port_sort_key(entry):
    name, port = entry
    lowered = name.lower()
    if any(hint in lowered for hint in WINDOWS_CDC_HINTS):
        priority = 0
    elif any(hint in lowered for hint in WINDOWS_USB_HINTS):
        priority = 1
    else:
        priority = 2
    digits = port[3:] if port.upper().startswith("COM") else ""
    number = int(digits) if digits.isdigit() else 9999
    return (priority, number, port)


def discover_ports():
    if os.name == "nt":
        entries = []
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\SERIALCOMM") as key:
                index = 0
                while True:
                    try:
                        name, value, _ = winreg.EnumValue(key, index)
                        index += 1
                    except OSError:
                        break
                    if not isinstance(value, str):
                        continue
                    lowered = str(name).lower()
                    if any(skip in lowered for skip in WINDOWS_SKIP_HINTS):
                        continue
                    entries.append((str(name), value))
        except OSError:
            return [], []
        entries.sort(key=windows_port_sort_key)
        seen = []
        for _, port in entries:
            if port not in seen:
                seen.append(port)
        return seen, []

    patterns = MACOS_PATTERNS if sys.platform == "darwin" else LINUX_PATTERNS
    ports = []
    warnings = []
    for pattern in patterns:
        for path in sorted(glob.glob(pattern)):
            if path in ports:
                continue
            if sys.platform.startswith("linux") and not os.access(path, os.R_OK | os.W_OK):
                warnings.append(
                    "Permission denied on %s. Add your user to the dialout group (usermod -aG dialout $USER as root), then log out and back in."
                    % path
                )
                continue
            ports.append(path)
    return ports, warnings


def normalize_windows_port(path):
    if path.startswith("\\\\.\\"):
        return path
    return "\\\\.\\%s" % path


def posix_baud_flag(baud):
    name = "B%d" % baud
    if not hasattr(termios, name):
        raise ValueError("Unsupported baud rate: %d" % baud)
    return getattr(termios, name)


class SerialPort:
    def __init__(self, path, baud=DEFAULT_BAUD):
        self.path = path
        self.baud = baud
        self._closed = False
        if os.name == "nt":
            self._fd = None
            self._handle = self._open_windows(path, baud)
        else:
            self._handle = None
            self._fd = self._open_posix(path, baud)

    def _open_posix(self, path, baud):
        flag = posix_baud_flag(baud)
        fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            settings = termios.tcgetattr(fd)
            settings[0] = 0
            settings[1] = 0
            settings[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
            settings[3] = 0
            settings[4] = flag
            settings[5] = flag
            termios.tcsetattr(fd, termios.TCSANOW, settings)
        except BaseException:
            os.close(fd)
            raise
        return fd

    def _open_windows(self, path, baud):
        handle = _kernel32.CreateFileW(
            normalize_windows_port(path),
            GENERIC_READ | GENERIC_WRITE,
            0,
            None,
            OPEN_EXISTING,
            0,
            None,
        )
        if not handle or handle == INVALID_HANDLE_VALUE:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            dcb = DCB()
            dcb.DCBlength = ctypes.sizeof(DCB)
            if not _kernel32.GetCommState(handle, ctypes.byref(dcb)):
                raise ctypes.WinError(ctypes.get_last_error())
            dcb.BaudRate = baud
            dcb.ByteSize = 8
            dcb.Parity = 0
            dcb.StopBits = 0
            dcb.flags = DCB_FLAGS_8N1_DTR
            if not _kernel32.SetCommState(handle, ctypes.byref(dcb)):
                raise ctypes.WinError(ctypes.get_last_error())
            timeouts = COMMTIMEOUTS(0xFFFFFFFF, 0, 0, 0, 500)
            if not _kernel32.SetCommTimeouts(handle, ctypes.byref(timeouts)):
                raise ctypes.WinError(ctypes.get_last_error())
            _kernel32.EscapeCommFunction(handle, CLRRTS)
            _kernel32.EscapeCommFunction(handle, SETDTR)
            _kernel32.PurgeComm(handle, PURGE_RXCLEAR | PURGE_TXCLEAR)
        except BaseException:
            _kernel32.CloseHandle(handle)
            raise
        return handle

    def fileno(self):
        return self._fd

    def read_ready(self):
        if self._closed:
            raise OSError("port is closed")
        if os.name != "nt":
            try:
                received = os.read(self._fd, 4096)
            except BlockingIOError:
                return b""
            if received == b"":
                raise OSError("the board is gone")
            return received
        buf = ctypes.create_string_buffer(4096)
        count = wintypes.DWORD()
        if not _kernel32.ReadFile(self._handle, buf, 4096, ctypes.byref(count), None):
            raise OSError("the board is gone")
        return buf.raw[:count.value]

    def write(self, data):
        if self._closed:
            raise OSError("port is closed")
        view = memoryview(data)
        total = len(view)
        written = 0
        deadline = time.monotonic() + WRITE_TIMEOUT_SECONDS
        if os.name != "nt":
            while written < total:
                try:
                    chunk = os.write(self._fd, view[written:])
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise OSError("serial write timed out")
                    select.select([], [self._fd], [], 0.02)
                    continue
                if chunk <= 0:
                    raise OSError("the board is gone")
                written += chunk
            return
        while written < total:
            remaining = bytes(view[written:])
            count = wintypes.DWORD()
            if not _kernel32.WriteFile(self._handle, remaining, len(remaining), ctypes.byref(count), None):
                raise OSError("the board is gone")
            if count.value == 0:
                if time.monotonic() >= deadline:
                    raise OSError("serial write timed out")
                time.sleep(0.01)
                continue
            written += count.value

    def wait_readable(self, timeout):
        if self._closed:
            return False
        if os.name != "nt":
            ready, _, _ = select.select([self._fd], [], [], max(0.0, timeout))
            return bool(ready)
        if timeout > 0:
            time.sleep(min(0.015, timeout))
        return True

    def close(self):
        if self._closed:
            return
        self._closed = True
        if os.name == "nt":
            if self._handle is not None:
                _kernel32.CloseHandle(self._handle)
                self._handle = None
        else:
            if self._fd is not None:
                os.close(self._fd)
                self._fd = None


class TerminalSession:
    def __init__(self, enabled):
        self.enabled = bool(enabled)
        self._fd = sys.stdin.fileno() if (self.enabled and os.name != "nt") else None
        self._saved = None

    def __enter__(self):
        if self._fd is not None:
            self._saved = termios.tcgetattr(self._fd)
            tty.setcbreak(self._fd)
        return self

    def __exit__(self, *_):
        if self._fd is not None and self._saved is not None:
            termios.tcsetattr(self._fd, termios.TCSADRAIN, self._saved)
            self._saved = None

    def wait_events(self, serial_port, timeout):
        if os.name != "nt":
            watched = []
            if self._fd is not None:
                watched.append(self._fd)
            if serial_port is not None:
                watched.append(serial_port.fileno())
            if not watched:
                time.sleep(max(0.0, timeout))
                return False, False
            ready, _, _ = select.select(watched, [], [], max(0.0, timeout))
            board_ready = serial_port is not None and serial_port.fileno() in ready
            key_ready = self._fd is not None and self._fd in ready
            return board_ready, key_ready

        if self.enabled and msvcrt.kbhit():
            return serial_port is not None, True
        if timeout > 0:
            time.sleep(min(0.015, timeout))
        return serial_port is not None, (self.enabled and msvcrt.kbhit())

    def read_keys(self):
        if not self.enabled:
            return ""
        if os.name != "nt":
            data = os.read(self._fd, 64).decode("utf-8", "replace")
            return None if data == "" else data
        chars = []
        while msvcrt.kbhit():
            ch = msvcrt.getwch()
            if ch in ("\x00", "\xe0"):
                if msvcrt.kbhit():
                    msvcrt.getwch()
                continue
            if ch == "\x03":
                raise KeyboardInterrupt
            chars.append(ch)
        return "".join(chars)
