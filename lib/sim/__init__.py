# Makes the openEMS DLLs findable before any lib.sim module imports CSXCAD or openEMS. Windows does not search the
# openEMS folder by itself, and Python runs this file before every module of the package.

# =========================================
# Imports
# =========================================

import os

from lib.support.defines import OPENEMS_DIR

# =========================================
# openEMS DLLs
# =========================================

os.add_dll_directory(str(OPENEMS_DIR))
