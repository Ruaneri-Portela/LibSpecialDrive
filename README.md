# LibSpecialDrive

**LibSpecialDrive** is a lightweight C library designed to identify and manage special-purpose drives using the **protective MBR**.  
It automatically detects USB drives, recognizes their partitions, and retrieves mount points for seamless integration with Python applications.

## Features

- Cross-platform support: **macOS**, **Linux**, and **Windows**
- Fully written in **C** with no external dependencies
- Uses **CMake** for easy build and configuration
- Automatically detects and tags drives using the **protective MBR**
- Provides convenient APIs for integration with higher-level applications (e.g., Python)

## Build Instructions

```bash
mkdir build
cd build
cmake ..
make
sudo make install
```

## Python binding

`python/SpecialDrive.py` is the ctypes binding for this library
(moved here from the CaptureAPI repo, where it lived under `Python/`).
It loads `libSpecialDrive` `.dll`/`.so`/`.dylib` by filename from the
current directory (or loader path):

```python
import sys
sys.path.insert(0, "python")  # directory containing SpecialDrive.py
from SpecialDrive import LibSpecialDrive

drv = LibSpecialDrive()  # raises RuntimeError if the handle cannot be created
```
