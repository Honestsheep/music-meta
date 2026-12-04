# -*- coding: utf-8 -*-
"""统一输出。

Windows 控制台默认 GBK，这里在导入时就把 stdout 切成 UTF-8，
并顺手改代码页，避免中文日志乱码。
"""

import os
import sys


def setup_console():
    if os.name == 'nt':
        try:
            import ctypes
            ctypes.windll.kernel32.SetConsoleOutputCP(65001)
            ctypes.windll.kernel32.SetConsoleCP(65001)
        except Exception:
            pass
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8')
        except Exception:
            pass


def log(msg):
    print(msg, flush=True)
