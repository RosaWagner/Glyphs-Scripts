# MenuTitle: Create Punt Volat
# -*- coding: utf-8 -*-
from __future__ import division, print_function, unicode_literals
__doc__ = """
Creates (or updates) the Catalan middle dot glyphs from dotaccentcmb:
  periodcentered.loclCAT       (between l and l,     RSB linked to ldot)
  periodcentered.loclCAT.cap   (between L and L,     width 0)
  periodcentered.loclCAT.sc    (between L.sc / L.sc, width 0, only if L.sc exists)
In every master the dot is centered between the two stems using spacing only:
no anchors, automatic alignment off, sidebearings locked with metrics keys.
The stems are measured at the height of the dot's center, so slanted stems
(italics) are centered correctly; the metrics key values are read back from
Glyphs, so they match its italic sidebearing measurement.
The vertical position is taken from the dotaccentcmb in Ldot / ldot / Ldot.sc.
"""

from GlyphsApp import Glyphs, GSGlyph, GSComponent

DOT = "dotaccentcmb"

# new glyph, base letter, letter+dot glyph, lowercase?
TARGETS = [
	("periodcentered.loclCAT", "l", "ldot", True),
	("periodcentered.loclCAT.cap", "L", "Ldot", False),
	("periodcentered.loclCAT.sc", "L.sc", "Ldot.sc", False),
]


def stemEdges(layer, y):
	"""Left and right edge of the first stem, measured at height y."""
	hits = layer.intersectionsBetweenPoints((-2000, y), (layer.width + 2000, y), components=True)
	xs = sorted(p.x for p in list(hits)[1:-1])
	if len(xs) < 2:
		return None
	return xs[0], xs[1]


def dotY(xdotLayer):
	for c in xdotLayer.components:
		if c.componentName == DOT:
			return c.position.y
	return None


Font = Glyphs.font
Font.disableUpdateInterface()
report = []
processedNames = []

try:
	if not Font.glyphs[DOT]:
		raise Exception("%s is missing" % DOT)

	for newName, baseName, xdotName, isLowercase in TARGETS:
		base, xdot = Font.glyphs[baseName], Font.glyphs[xdotName]
		if not base:
			if baseName == "L.sc":
				continue  # no small caps in this font: skip silently
			report.append("⚠️ %s skipped: %s is missing" % (newName, baseName))
			continue
		if not xdot:
			report.append("⚠️ %s skipped: %s is missing" % (newName, xdotName))
			continue

		glyph = Font.glyphs[newName]
		created = glyph is None
		if created:
			glyph = GSGlyph(newName)
			Font.glyphs.append(glyph)
			try:
				glyph.updateGlyphInfo()
			except Exception:
				pass

		glyph.color = 4  # green label
		processedNames.append(newName)

		# glyph-level keys: lowercase RSB follows ldot, caps/sc keep width 0
		glyph.leftMetricsKey = None
		glyph.rightMetricsKey = xdotName if isLowercase else None
		glyph.widthMetricsKey = None if isLowercase else "=0"

		for master in Font.masters:
			mid = master.id
			layer = glyph.layers[mid]
			baseLayer = base.layers[mid]
			xdotLayer = xdot.layers[mid]
			dotLayer = Font.glyphs[DOT].layers[mid]
			label = "%s (%s)" % (newName, master.name)

			y = dotY(xdotLayer)
			if y is None:
				report.append("⚠️ %s: no %s in %s, dot placed at y=0" % (label, DOT, xdotName))
				y = 0
			dotBounds = dotLayer.bounds
			dotWidth = dotBounds.size.width
			# stems measured at the height of the dot's center (matters for slanted stems)
			centerY = y + dotBounds.origin.y + dotBounds.size.height / 2.0

			edges = stemEdges(baseLayer, centerY)
			if edges is None:
				report.append("⚠️ %s: could not measure the stem of %s" % (label, baseName))
				continue
			stemLeft, stemRight = edges

			# width: lowercase = extra width of ldot over l; caps / sc = 0
			width = round(xdotLayer.width - baseLayer.width) if isLowercase else 0

			# In this glyph's coordinates the first stem's right edge is at
			# stemRight - base width; the next stem's left edge at width + stemLeft
			center = (stemRight - baseLayer.width + width + stemLeft) / 2.0
			left = round(center - dotWidth / 2.0)  # real left edge of the dot

			layer.shapes = []
			layer.anchors = []
			component = GSComponent(DOT)
			layer.shapes.append(component)
			component.automaticAlignment = False
			component.position = (left - dotBounds.origin.x, y)
			layer.width = width

			# lock the sidebearings so moving dotaccentcmb does not change spacing.
			# Values are read back from Glyphs: in italic masters it measures them
			# on the de-slanted outline, so they differ from the real edges.
			layer.leftMetricsKey = "=%d" % round(layer.LSB)
			layer.rightMetricsKey = None if isLowercase else "=%d" % round(layer.RSB)
			layer.widthMetricsKey = None
			layer.syncMetrics()

			# check the result after syncing the keys
			placed = layer.bounds.origin.x
			if abs(placed - left) > 1:
				report.append("⚠️ %s: dot left edge at %d, expected %d" % (label, round(placed), left))
			if abs(layer.width - width) > 1:
				report.append("⚠️ %s: width %d after syncing, expected %d%s" % (
					label, layer.width, width, " (RSB of %s does not come from its dot?)" % xdotName if isLowercase else ""))

			report.append("%s %s: LSB %d, RSB %s, width %d, dot y %g" % (
				"＋" if created else "↻", label, layer.LSB,
				xdotName if isLowercase else int(round(layer.RSB)), layer.width, y))

	# Add the glyphs at the end of the glyphOrder parameter, unless already listed
	glyphOrder = Font.customParameters["glyphOrder"]
	if glyphOrder is None:
		report.append("ℹ️ No glyphOrder parameter in Font Info: order left as is")
	else:
		glyphOrder = list(glyphOrder)
		missing = [n for n in processedNames if n not in glyphOrder]
		if missing:
			Font.customParameters["glyphOrder"] = glyphOrder + missing
			report.append("➕ Added to glyphOrder: %s" % ", ".join(missing))
		else:
			report.append("✓ glyphOrder already contains the punt volat glyphs")

except Exception as e:
	Glyphs.showMacroWindow()
	import traceback
	print("\n⚠️ 'Create Punt Volat' Script Error:\n")
	print(traceback.format_exc())
	raise e

finally:
	Font.enableUpdateInterface()

# report goes to the Macro window in the background (not opened)
print("\n".join(report))
print("✅ Done (＋ created, ↻ updated)")

# Review tab: precomposed Ldot glyphs on line 1, new middle dots on line 2
hasSC = Font.glyphs["L.sc"] is not None
line1 = "/Ldot/L/ldot/l"
line2 = "/L/periodcentered.loclCAT.cap/L/space/l/periodcentered.loclCAT/l"
if hasSC:
	line1 += "/space/Ldot.sc/L.sc"
	line2 += "/space/L.sc/periodcentered.loclCAT.sc/L.sc"
Font.newTab(line1 + "\n" + line2)
