# MenuTitle: Shift Anchor on Origin
# -*- coding: utf-8 -*-
from __future__ import division, print_function, unicode_literals
__doc__ = """
Shift the outline of selected glyphs so their anchor is positioned at the left sidebearing edge.
Applies to every master layer of each selected glyph (each master uses its own italic angle).
For non-italic fonts: anchor at x=0
For italic fonts: account for italic angle offset
Priority: single anchor > "_top" > "_bottom" > any anchor starting with "_"
"""

import math
from AppKit import NSAffineTransform
from GlyphsApp import Glyphs


def shiftMatrix(xShift):
	transform = NSAffineTransform.transform()
	transform.translateXBy_yBy_(xShift, 0)
	return transform.transformStruct()


def findAnchor(layer):
	"""
	Find the appropriate anchor based on priority rules.
	Priority: single anchor > "_top" > "_bottom" > any anchor starting with "_"
	"""
	anchors = layer.anchors

	if len(anchors) == 0:
		return None
	if len(anchors) == 1:
		return next(iter(anchors.values()))

	# Multiple anchors: check for _top, then _bottom, then first _
	for anchor in anchors:
		if anchor.name == "_top":
			return anchor

	for anchor in anchors:
		if anchor.name == "_bottom":
			return anchor

	for anchor in anchors:
		if anchor.name.startswith("_"):
			return anchor

	return None


Font = Glyphs.font
Font.disableUpdateInterface()

try:
	selectedGlyphs = []
	for layer in Font.selectedLayers:
		if layer and layer.parent and layer.parent not in selectedGlyphs:
			selectedGlyphs.append(layer.parent)

	masterLayers = [
		layer
		for glyph in selectedGlyphs
		for layer in glyph.layers
		if layer.isMasterLayer
	]

	shiftedGlyphs = []

	def computeShift(anchor, master):
		# Target X: 0 upright; on the italic left sidebearing edge in italics
		italicAngle = master.italicAngle
		if italicAngle == 0:
			targetX = 0
		else:
			# At y = xHeight/2 the edge is at x=0; it slants with the italic angle
			targetX = round((anchor.y - master.xHeight / 2.0) * math.tan(math.radians(italicAngle)))
		# Rounded so outlines move by whole units (upright and italic masters)
		return targetX, round(targetX - anchor.x)

	for thisLayer in masterLayers:
		layerLabel = "{} ({})".format(thisLayer.parent.name, thisLayer.name)
		master = thisLayer.master
		anchor = findAnchor(thisLayer)

		# --- Foreground ---
		xShift = 0
		if anchor is None:
			print("⚠️ {}: No anchor found".format(layerLabel))
		else:
			targetX, xShift = computeShift(anchor, master)
			if xShift == 0:
				print("✓ {}: Anchor already at target position (x={})".format(layerLabel, targetX))
			else:
				# Apply shift to outline (this also shifts the anchor)
				thisLayer.applyTransform(shiftMatrix(xShift))
				if thisLayer.parent not in shiftedGlyphs:
					shiftedGlyphs.append(thisLayer.parent)

		# --- Background ---
		# Uses the background's own anchor, so it is fixed even when the
		# foreground was already shifted in an earlier run.
		background = thisLayer.background
		if background is None or (not background.shapes and not background.anchors):
			continue
		bgAnchor = findAnchor(background)
		if bgAnchor is not None:
			bgTargetX, bgShift = computeShift(bgAnchor, master)
		else:
			# No anchor in background: follow the foreground shift
			bgShift = xShift
			if bgShift:
				print("⚠️ {}: no anchor in background, shifted by foreground amount ({})".format(layerLabel, bgShift))
		if bgShift != 0:
			background.applyTransform(shiftMatrix(bgShift))
			print("↔︎ {}: background shifted by {}".format(layerLabel, bgShift))
			if thisLayer.parent not in shiftedGlyphs:
				shiftedGlyphs.append(thisLayer.parent)

	# Brace/bracket layers are NOT shifted: warn so they can be checked by hand
	for glyph in shiftedGlyphs:
		specialLayers = [
			layer.name for layer in glyph.layers
			if layer.isSpecialLayer and not layer.isMasterLayer
		]
		if specialLayers:
			Glyphs.showMacroWindow()
			print("⚠️ {}: brace/bracket layers NOT shifted: {}".format(glyph.name, ", ".join(specialLayers)))

except Exception as e:
	Glyphs.showMacroWindow()
	print("\n⚠️ 'Shift Anchor on Origin' Script Error:\n")
	import traceback
	print(traceback.format_exc())
	print()
	raise e

finally:
	Font.enableUpdateInterface()  # re-enables UI updates in Font View

print("✅ Complete: %s (all masters)" % (", ".join([glyph.name for glyph in selectedGlyphs])))
