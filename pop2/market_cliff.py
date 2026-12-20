"""Optional join in the sunlit face of the level-one market cliff."""

import numpy


# Existing limestone, ochre, slate and shadow colours from the market.
INKS = {
    'b': (211, 194, 176), 'A': (246, 237, 194), 'C': (220, 211, 176),
    'D': (211, 194, 159), 'E': (202, 184, 149), 'F': (184, 141, 100),
    'G': (159, 133, 108), 'H': (133, 108, 100), 'q': (229, 176, 108),
    'r': (229, 159, 100), '3': (141, 133, 133), '5': (125, 125, 125),
    '6': (116, 116, 108), '7': (108, 108, 100), 't': (149, 100, 75),
    'u': (159, 75, 50), 'v': (108, 59, 43), 'y': (49, 33, 24),
    'z': (83, 3, 0),
}

# Scene (34, 91) in room 14. Dots leave the underlying drawing alone.
# Continue the cleft into the grey facet, then turn the sunlit rim
# towards the left as it reaches the sea.
FACE = (
    'DCA',
    'CADD',
    'CADGF.............DG',
    'DDDrH67........GDDGr',
    'DDqrH7......H7vuHtGq',
    'DqrG7.......7tvvtFqrD',
    'DGrt........vuvttGrDC',
    'rrtH........vttrqHGECCC',
    'rGt.........vtDqru7GrCDD',
    'Ft...........tDrquvHrCAA',  # 100
    'rt...........rDDrtvHrDAAC',
    '............tGrrGHtGqCADD',
    '............urrqDHGGqCADDC',
    '...........vrqGDDqHDACADD',
    '...........trrHqCDGrrDADE',
    '...........trr5rACDrrCDDG',
    '...........Hrq5rCDDqtGEDGr',
    '...........vrrHHrCDDHGDCt',
    '...........vtD6rGDDDHrDrG',
    '...........vGDGGGEDGrqCrD',  # 110
    '...........vHDCqD3GrrDA.C',
    '...........vtCCDG76GqAC.D',
    '...........vHCACG67HEDD',
    '...........7GCCDr57tGEA',
    '...........tDDAEG5667HEDC',
    '...........HrDCDH767GEqDD',
    '...........HEDC3t67HGrDAC',
    '...........3DCbH67HqACAD',
    '...........DCDDH6HGqCAAD',
    '...........DrDGH7tDACAED',  # 120
    '...........DEb3HGrCACDD',
    '...............GGqDACDDG',
    '...............HGDACADGr',
    '...............HEDACDGr',
    '..............rGrACDDH',
    '..............HqACCDrH',
    '..............HDDCDr',
    '..............rCCDGr',
    '..............GCDDH',
    '..............rCDGtv',  # 130
    '.............DCCEHvvv',
    '.............CADGtvyz',
    '............DCEHtvyzz',
    '............CGHvvyyzz',
    '..............GHvzy',
)


def market_cliff(cover):
    """Sparse strokes shared by the cliff and its reflection."""
    strokes = [(34 + x, 91 + y, INKS[mark])
               for y, row in enumerate(FACE) for x, mark in enumerate(row) if mark != '.']
    x, y, ink = map(numpy.asarray, zip(*strokes))
    visible = ~cover[y, x]
    return x[visible], y[visible], ink[visible].astype(numpy.uint8)
