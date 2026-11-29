"""Desktop / Start menu shortcuts for the single-file exe (Windows only).

The exe has no installer, so nothing else creates them. The .lnk is written through the Shell's
IShellLinkW + IPersistFile COM interfaces called with ctypes: wide-char all the way, so a localized
folder such as "OneDrive\\Рабочий стол" works (WScript.Shell converts the path to the ANSI code page
and fails there). The shortcut carries the app's AppUserModelID, so a pinned or launched shortcut
groups with the running window on the taskbar.
"""
import sys
from pathlib import Path

NAME = "Conan Exiles Mod Manager.lnk"
APP_ID = "obervinov.ConanModManager"
DESCRIPTION = "Conan Exiles Mod Manager"
FOLDERS = {  # KNOWNFOLDERID: the real, possibly redirected/localized, folder
    "Desktop": "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}",
    "Programs": "{A77F5D77-2E2B-44C3-A6A2-ABA601054A51}",  # Start menu
}
PLACES = ("Desktop", "Programs")

CLSID_ShellLink = "{00021401-0000-0000-C000-000000000046}"
IID_IShellLinkW = "{000214F9-0000-0000-C000-000000000046}"
IID_IPersistFile = "{0000010B-0000-0000-C000-000000000046}"
IID_IPropertyStore = "{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}"
PKEY_AppUserModel_ID = ("{9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3}", 5)

# vtable slots (IUnknown takes 0-2)
_QI, _RELEASE = 0, 2
_SL_SET_DESCRIPTION, _SL_SET_WORKDIR, _SL_SET_ICON, _SL_SET_PATH = 7, 9, 17, 20
_PF_SAVE = 6
_PS_SET_VALUE, _PS_COMMIT = 6, 7


def target():
    """The exe to point at, or None when running from source (a shortcut to python.exe is no use)."""
    if sys.platform == "win32" and getattr(sys, "frozen", False):
        return Path(sys.executable)
    return None


if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    class GUID(ctypes.Structure):
        _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                    ("Data4", ctypes.c_ubyte * 8)]

    class PROPERTYKEY(ctypes.Structure):
        _fields_ = [("fmtid", GUID), ("pid", wintypes.DWORD)]

    class PROPVARIANT(ctypes.Structure):  # only the VT_LPWSTR shape; 16 bytes on x86, 24 on x64
        _fields_ = [("vt", wintypes.WORD), ("r1", wintypes.WORD), ("r2", wintypes.WORD), ("r3", wintypes.WORD),
                    ("pwszVal", ctypes.c_wchar_p), ("pad", ctypes.c_void_p)]

    _ole32 = ctypes.OleDLL("ole32")  # OleDLL: a failed HRESULT raises OSError
    _shell32 = ctypes.OleDLL("shell32")
    _ole32.CoTaskMemFree.restype = None
    _ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]

    def _guid(text):
        g = GUID()
        _ole32.CLSIDFromString(ctypes.c_wchar_p(text), ctypes.byref(g))
        return g

    def _vtbl(obj):
        return ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents

    def _call(obj, slot, argtypes, *args):
        """Call vtable slot `slot` of COM pointer `obj`; a failed HRESULT raises OSError."""
        proto = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *argtypes)
        return proto(_vtbl(obj)[slot])(obj, *args)

    def _release(obj):
        if obj and obj.value:
            ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)(_vtbl(obj)[_RELEASE])(obj)

    def _query(obj, iid):
        out = ctypes.c_void_p()
        _call(obj, _QI, [ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)],
              ctypes.byref(_guid(iid)), ctypes.byref(out))
        return out

    def folder(place):
        """Real path of a known folder (Desktop may be redirected into OneDrive and localized)."""
        p = ctypes.c_void_p()
        _shell32.SHGetKnownFolderPath(ctypes.byref(_guid(FOLDERS[place])), 0, None, ctypes.byref(p))
        try:
            return Path(ctypes.wstring_at(p.value))
        finally:
            _ole32.CoTaskMemFree(p)

    def write_link(lnk, exe, app_id=APP_ID):
        """Create or overwrite the .lnk at `lnk` pointing to `exe`."""
        hr = ctypes.windll.ole32.CoInitializeEx(None, 2)  # STA, like the Tk thread; S_FALSE if already done
        link, store, pf = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
        try:
            _ole32.CoCreateInstance(ctypes.byref(_guid(CLSID_ShellLink)), None, 1,  # CLSCTX_INPROC_SERVER
                                    ctypes.byref(_guid(IID_IShellLinkW)), ctypes.byref(link))
            _call(link, _SL_SET_PATH, [ctypes.c_wchar_p], str(exe))
            _call(link, _SL_SET_WORKDIR, [ctypes.c_wchar_p], str(Path(exe).parent))
            _call(link, _SL_SET_ICON, [ctypes.c_wchar_p, ctypes.c_int], str(exe), 0)
            _call(link, _SL_SET_DESCRIPTION, [ctypes.c_wchar_p], DESCRIPTION)
            try:  # taskbar grouping; the shortcut still works without it
                store = _query(link, IID_IPropertyStore)
                key = PROPERTYKEY(_guid(PKEY_AppUserModel_ID[0]), PKEY_AppUserModel_ID[1])
                pv = PROPVARIANT(vt=31, pwszVal=app_id)  # VT_LPWSTR
                _call(store, _PS_SET_VALUE, [ctypes.POINTER(PROPERTYKEY), ctypes.POINTER(PROPVARIANT)],
                      ctypes.byref(key), ctypes.byref(pv))
                _call(store, _PS_COMMIT, [])
            except OSError:
                pass
            pf = _query(link, IID_IPersistFile)
            _call(pf, _PF_SAVE, [ctypes.c_wchar_p, wintypes.BOOL], str(lnk), True)
        finally:
            for obj in (pf, store, link):
                _release(obj)
            if hr in (0, 1):
                ctypes.windll.ole32.CoUninitialize()


def create(exe, places=PLACES):
    """Writes the shortcuts. Returns (created paths, failures as (path or place, message))."""
    if sys.platform != "win32":
        return [], [(p, "Windows only") for p in places]
    made, failed = [], []
    for place in places:
        where = place
        try:
            where = str(folder(place) / NAME)
            write_link(where, exe)
            made.append(where)
        except OSError as e:
            failed.append((where, e.strerror or str(e)))
    return made, failed
