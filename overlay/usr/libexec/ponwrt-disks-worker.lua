#!/usr/bin/lua5.1
-- SPDX-License-Identifier: MIT
require('nixio').umask('077')
os.exit(require('luci.ponwrt_disks').worker(arg[1]) and 0 or 1)
