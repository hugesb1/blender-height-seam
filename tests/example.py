# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic two-island coupon. No Painter installation or commercial assets."""
import numpy as np

VERTICES = [(-1,-1,0), (0,-1,0), (1,-1,0), (-1,1,0), (0,1,0), (1,1,0)]
QUADS = [(0,1,4,3), (1,2,5,4)]
UV = np.array([[(8,16),(40,16),(40,80),(8,80)],
               [(80,88),(80,120),(16,120),(16,88)]],dtype=float)
TRI = [[0,1,2],[0,2,3]]
FACES = np.asarray(QUADS)[:,TRI].reshape(-1,3)
CORNERS = UV[:,TRI].reshape(-1,3,2)/128.0


def example():
    # One continuous procedural surface in texel coordinates.
    def h(x,y):
        z = x - 0.6 - 1.1*np.sin(y*.21)
        return (0.12*np.sin(y*.29+x*.08)
                - 0.29*np.exp(-.54*z*z)*(.68+.32*np.cos(y*.23))
                + 0.18*np.exp(-.65*(y-0.09*x)**2))
    source = np.zeros((128,128),dtype=np.float32)
    y,x = np.mgrid[16:80,8:40]
    source[y,x] = h(x+.5-40,y+.5-48)
    y,x = np.mgrid[88:120,16:80]
    source[y,x] = h(y+.5-88,48-x-.5)
    # Both original gutters repeat one sample, as observed on the study edge.
    for k in range(2):
        source[16:80,40+k] = source[88,16:80][::-1]
        source[87-k,16:80] = source[16:80,39][::-1]
    return source
