#MenuTitle: Rename Layer in Selected Glyphs
# -*- coding: utf-8 -*-
__doc__ = """
Renames every layer called OLD_NAME to NEW_NAME in the selected glyphs.
Master layers are skipped (their name comes from the master).
"""

from GlyphsApp import Glyphs

OLD_NAME = "Old name"
NEW_NAME = "New name"

font = Glyphs.font
renamed = 0
font.disableUpdateInterface()
try:
	for glyph in {layer.parent for layer in font.selectedLayers}:
		for layer in glyph.layers:
			if layer.name == OLD_NAME and not layer.isMasterLayer:
				layer.name = NEW_NAME
				renamed += 1
finally:
	font.enableUpdateInterface()
print("Renamed %d layers" % renamed)
