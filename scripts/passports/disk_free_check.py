"""Print free disk; exit nonzero below 6 GB so the pilot stops instead of starving the readers."""
import shutil, sys
free = shutil.disk_usage("/").free / 1e9
print(f"disk free {free:.1f} GB")
sys.exit(0 if free > 6 else 1)
