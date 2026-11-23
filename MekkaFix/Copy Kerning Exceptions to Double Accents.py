# MenuTitle: Copy Kerning Exceptions to Double Accents
# -*- coding: utf-8 -*-
from __future__ import division, print_function, unicode_literals
__doc__ = """
Copies Kerning exceptions with abreve, acircumflex, ecircumflex, ocircumflex, udieresis into Vietnamese and Pinyin double accents.
"""

from GlyphsApp import Glyphs

thisFont = Glyphs.font  # frontmost font
allGlyphNames = [g.name for g in thisFont.glyphs if g.export]

baseGlyphNames = (
	"Abreve", "Acircumflex", "Adieresis", "Ecircumflex", "Edieresis", "Ocircumflex", "Odieresis", "Udieresis", "Ohorn", "Uhorn", "abreve", "adieresis", "acircumflex", "ecircumflex", "edieresis", "obreve", "ocircumflex", "odieresis", "udieresis", "ohorn", "uhorn"
)

baseGlyphNames = [g for g in baseGlyphNames if thisFont.glyphs[g] and thisFont.glyphs[g].export]


def nameForKerningKey(key):
	# Kerning keys can be group names (str), glyph IDs, or bridged ObjC number types.
	if hasattr(key, "startswith"):
		if key.startswith("@"):
			return key
		glyph = thisFont.glyphForId_(key)
		if glyph:
			return glyph.name
		if hasattr(key, "stringValue"):
			key = key.stringValue()
		else:
			return None

	glyph = thisFont.glyphForId_(key)
	if glyph:
		return glyph.name

	try:
		glyph = thisFont.glyphForId_(str(int(float(key))))
		if glyph:
			return glyph.name
	except Exception:
		pass

	try:
		keyString = str(key)
		if keyString.startswith("@"):
			return keyString
		glyph = thisFont.glyphForId_(keyString)
		if glyph:
			return glyph.name
	except Exception:
		pass

	return None

# brings macro window to front and clears its log:
Glyphs.clearLog()
Glyphs.showMacroWindow()

for baseGlyphName in baseGlyphNames:
	baseGlyphID = thisFont.glyphs[baseGlyphName].id
	doubleaccentIDs = [thisFont.glyphs[g].id for g in allGlyphNames if g.startswith(baseGlyphName) and g != baseGlyphName and "." not in g]
	print("\nCopying exceptions for: %s" % baseGlyphName)
	if doubleaccentIDs:
		for thisMaster in thisFont.masters:
			print(" Master: %s" % repr(thisMaster))
			masterKerning = thisFont.kerning[thisMaster.id]

			# abreve on the left side:
			leftKerning = masterKerning.get(baseGlyphID)
			if hasattr(leftKerning, "items"):
				for rightKey, kernValue in leftKerning.items():
					for doubleaccentID in doubleaccentIDs:

						# get the name of the double accent:
						doubleaccentName = thisFont.glyphForId_(doubleaccentID).name

						# if rightKey is a glyph ID, it must be converted into a glyph name:
						rightKeyName = nameForKerningKey(rightKey)
						if not rightKeyName:
							print("  Skipped unresolved right key: %s" % rightKey)
							continue

						thisFont.setKerningForPair(thisMaster.id, doubleaccentName, rightKeyName, kernValue)
						print("  Added: %s ⟺ %s (%.1f)" % (doubleaccentName, rightKeyName, kernValue))

			# abreve on the right side:
			for leftKey, rightKerning in masterKerning.items():
				if not hasattr(rightKerning, "get"):
					continue
				kernValue = rightKerning.get(baseGlyphID)
				if kernValue is not None:
					for doubleaccentID in doubleaccentIDs:

						# get the name of the double accent:
						doubleaccentName = thisFont.glyphForId_(doubleaccentID).name

						# if rightKey is a glyph ID, it must be converted into a glyph name:
						leftKeyName = nameForKerningKey(leftKey)
						if not leftKeyName:
							print("  Skipped unresolved left key: %s" % leftKey)
							continue

						thisFont.setKerningForPair(thisMaster.id, leftKeyName, doubleaccentName, kernValue)
						print("  Added: %s ⟺ %s (%.1f)" % (leftKeyName, doubleaccentName, kernValue))
