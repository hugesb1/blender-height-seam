# SPDX-License-Identifier: GPL-3.0-or-later
"""Strict data-only PNG output. Preserve the exact unsigned 16-bit RGB codes."""
import struct
import zlib
from pathlib import Path

import numpy as np

SIGNATURE = b'\x89PNG\r\n\x1a\n'


def dimensions(path):
    """Check dimensions before asking Blender to decode a normal map."""
    with Path(path).open('rb') as stream:
        header = stream.read(33)
    if (len(header)!=33 or header[:8]!=SIGNATURE or header[8:16]!=b'\0\0\0\rIHDR'
            or zlib.crc32(header[12:29]) != int.from_bytes(header[29:33],'big')):
        raise ValueError("Select a valid RGB PNG")
    w,h,bits,mode = struct.unpack('>IIBB',header[16:26])
    if not (0<w<=4096 and 0<h<=4096 and bits in (8,16) and mode in (2,6)):
        raise ValueError("Use RGB 8/16 PNG, up to 4096 × 4096. 请使用不超过 4K 的 RGB PNG")
    return w,h,bits


def _chunk(stream, name, data):
    stream.write(struct.pack('>I',len(data)))
    stream.write(name)
    stream.write(data)
    stream.write(struct.pack('>I',zlib.crc32(data,zlib.crc32(name))))


def write_new(path, rgb):
    """Write bottom-up OpenGL RGB16 in strips. Refuse to replace any file."""
    path = Path(path)
    if (path.suffix.lower()!='.png' or rgb.ndim!=3 or rgb.shape[2]!=3
            or rgb.dtype!=np.uint16 or min(rgb.shape[:2])<1 or max(rgb.shape[:2])>4096):
        raise ValueError("Expected an RGB16 .png up to 4096 × 4096")
    h,w,_ = rgb.shape
    with path.open('xb') as stream:
        stream.write(SIGNATURE)
        _chunk(stream,b'IHDR',struct.pack('>IIBBBBB',w,h,16,2,0,0,0))
        encoder = zlib.compressobj(4)
        for y in range(0,h,48):
            block = np.ascontiguousarray(rgb[::-1][y:y+48],dtype='>u2').view('u1').reshape(-1,w*6)
            sub = np.empty((len(block),1+w*6),dtype='u1')
            sub[:,0] = 1
            sub[:,1:7] = block[:,:6]
            sub[:,7:] = block[:,6:]-block[:,:-6]
            part = encoder.compress(sub.tobytes())
            if part:
                _chunk(stream,b'IDAT',part)
        _chunk(stream,b'IDAT',encoder.flush())
        _chunk(stream,b'IEND',b'')
