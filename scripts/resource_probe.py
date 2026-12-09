import sys


def peak_rss_bytes():
    if sys.platform != "win32":
        import resource

        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return peak if sys.platform == "darwin" else peak * 1024

    import ctypes as ct
    from ctypes import wintypes as w

    class Counters(ct.Structure):
        _fields_ = [("size", w.DWORD), ("page_faults", w.DWORD),
                    ("peak_working_set", ct.c_size_t), ("working_set", ct.c_size_t),
                    ("reserved", ct.c_size_t * 6)]

    current_process = ct.windll.kernel32.GetCurrentProcess
    current_process.restype = w.HANDLE
    collect = ct.windll.psapi.GetProcessMemoryInfo
    collect.argtypes = [w.HANDLE, ct.POINTER(Counters), w.DWORD]
    collect.restype = w.BOOL
    memory = Counters()
    memory.size = ct.sizeof(memory)
    return memory.peak_working_set if collect(current_process(), ct.byref(memory), memory.size) else None
