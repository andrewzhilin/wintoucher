"""
Sensel application package.
"""

__version__ = "0.1.0"

# Re-export the native sensel API implementation so that importing the
# package as `import sensel` provides the expected functions (getDeviceList,
# openDeviceByID, etc.). This keeps compatibility with the original examples
# which import `sensel` at the top level.
try:
	from .sensel import *  # type: ignore
except Exception:
	# If the package is not fully available (for example during packaging or
	# static analysis), avoid raising at import time.
	pass

