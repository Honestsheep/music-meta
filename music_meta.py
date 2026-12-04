#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""单文件入口。

保留这个名字是为了三件事：
  1. 绿色版打包仍然只有一个可执行文件名；
  2. 老脚本里 `python music_meta.py ...` 的用法不变；
  3. 源码读者一眼能看到入口在哪。

真正的实现都在 musicmeta/ 包里。
"""

import sys

from musicmeta.cli import main

if __name__ == '__main__':
    sys.exit(main())
