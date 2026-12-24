"""Plays the user and the game for the Windows tests: types keys, and records what programs get."""

import ctypes
import threading
import time
from ctypes import wintypes

from keyweight.keys import KEYS, get_key_name
from keyweight.windows import api, keymap
from keyweight.windows.simulator import MARKER

user32 = api.user32
KEYEVENTF_SCANCODE = 0x08
WM_INPUT = 0x00FF
WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)


def wait_for(condition, seconds=4):
    """Return condition()'s first true value, or fail."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        value = condition()
        if value:
            return value
        time.sleep(0.005)
    raise AssertionError("timed out")


def user(*events):
    """Press and release keys as a keyboard does: 'w+' is down, 'w-' is up. Only a scan code is given."""
    for event in events:
        code = KEYS[event[:-1]][1]
        flags = KEYEVENTF_SCANCODE | (api.KEYEVENTF_EXTENDEDKEY if code > 0xFF else 0)
        flags |= api.KEYEVENTF_KEYUP if event[-1] == "-" else 0
        one = (api.INPUT * 1)()
        one[0].type = api.INPUT_KEYBOARD
        one[0].ki = api.KEYBDINPUT(0, code & 0xFF, flags, 0, 0)
        assert user32.SendInput(1, one, ctypes.sizeof(api.INPUT)) == 1
        time.sleep(0.01)


def is_down(name):
    """Whether Windows says a key is down, which is what most games ask."""
    return bool(user32.GetAsyncKeyState(keymap.key_image(name).vk) & 0x8000)


class _Loop:
    """A thread with a Windows message loop, set up by setup() and ended by close()."""

    def __init__(self):
        """Start the thread and wait until it is set up."""
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        assert self._ready.wait(5)

    def _run(self):
        """Thread: set up, then handle messages."""
        self._id = api.kernel32.GetCurrentThreadId()
        self.setup()
        self._ready.set()
        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            user32.DispatchMessageW(ctypes.byref(message))
        self.teardown()

    def teardown(self):
        """Undo setup()."""

    def close(self):
        """End the thread."""
        user32.PostThreadMessageW(self._id, api.WM_QUIT, 0, 0)
        self._thread.join(5)


class HookLog(_Loop):
    """
    Records every key event Keyweight lets through, its own included.

    Windows asks the newest hook first, so this one has to be made before
    Keyweight's. events holds (key name, "+" or "-", sent by Keyweight?, time).
    """

    def setup(self):
        """Install the hook."""
        self.events = []
        self._callback = api.HOOKPROC(self._on_hook)
        self._hook = user32.SetWindowsHookExW(
            api.WH_KEYBOARD_LL, self._callback, api.kernel32.GetModuleHandleW(None), 0)
        assert self._hook

    def _on_hook(self, n_code, w_param, l_param):
        """Note the event and pass it on."""
        kb = ctypes.cast(l_param, ctypes.POINTER(api.KBDLLHOOKSTRUCT)).contents
        code = keymap.key_code(kb.vkCode, kb.scanCode, bool(kb.flags & 1))
        self.events.append((get_key_name(code), "-" if kb.flags & 0x80 else "+",
                            kb.dwExtraInfo == MARKER, time.perf_counter()))
        return user32.CallNextHookEx(None, n_code, w_param, l_param)

    def teardown(self):
        """Remove the hook."""
        user32.UnhookWindowsHookEx(self._hook)

    def of(self, name):
        """Return what happened to one key, as a string like '++-'."""
        return "".join(e[1] for e in self.events if e[0] == name)


class RAWINPUTDEVICE(ctypes.Structure):
    """Which kind of device to be told about."""

    _fields_ = [("usUsagePage", wintypes.USHORT), ("usUsage", wintypes.USHORT),
                ("dwFlags", wintypes.DWORD), ("hwndTarget", wintypes.HWND)]


class RAWKEYBOARD(ctypes.Structure):
    """RAWINPUT with a keyboard event in it, header included."""

    _fields_ = [("dwType", wintypes.DWORD), ("dwSize", wintypes.DWORD), ("hDevice", wintypes.HANDLE),
                ("wParam", wintypes.WPARAM), ("MakeCode", wintypes.USHORT), ("Flags", wintypes.USHORT),
                ("Reserved", wintypes.USHORT), ("VKey", wintypes.USHORT), ("Message", wintypes.UINT),
                ("ExtraInformation", wintypes.ULONG)]


class WNDCLASSW(ctypes.Structure):
    """A window class."""

    _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]


class RawInputLog(_Loop):
    """
    Records keys the way many games read them: raw input. events holds (scan code, "+" or "-").

    An extended key has 0x200 added to its code.
    """

    def setup(self):
        """Make a hidden window that gets raw input whatever is in front."""
        self.events = []
        user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        user32.DefWindowProcW.restype = ctypes.c_ssize_t
        user32.CreateWindowExW.restype = wintypes.HWND
        user32.CreateWindowExW.argtypes = [
            wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, *[ctypes.c_int] * 4,
            wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
        user32.GetRawInputData.argtypes = [
            wintypes.HANDLE, wintypes.UINT, ctypes.c_void_p, ctypes.POINTER(wintypes.UINT), wintypes.UINT]
        self._proc = WNDPROC(self._on_message)
        name = f"KeyweightRawInput{time.perf_counter_ns()}"
        cls = WNDCLASSW(lpfnWndProc=self._proc, lpszClassName=name,
                        hInstance=api.kernel32.GetModuleHandleW(None))
        assert user32.RegisterClassW(ctypes.byref(cls))
        window = user32.CreateWindowExW(0, name, name, 0, 0, 0, 0, 0, None, None, cls.hInstance, None)
        assert window
        device = RAWINPUTDEVICE(1, 6, 0x100, window)  # keyboards, RIDEV_INPUTSINK
        assert user32.RegisterRawInputDevices(ctypes.byref(device), 1, ctypes.sizeof(device))

    def _on_message(self, window, message, w_param, l_param):
        """Note keyboard input."""
        if message == WM_INPUT:
            data, size = RAWKEYBOARD(), wintypes.UINT(ctypes.sizeof(RAWKEYBOARD))
            user32.GetRawInputData(l_param, 0x10000003, ctypes.byref(data), ctypes.byref(size), 24)
            self.events.append((data.MakeCode | (data.Flags & 2) << 8, "-" if data.Flags & 1 else "+"))
        return user32.DefWindowProcW(window, message, w_param, l_param)
