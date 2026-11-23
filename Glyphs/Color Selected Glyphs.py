#MenuTitle: Color Selected Glyphs
# -*- coding: utf-8 -*-
__doc__="""
Colors selected glyphs to differentiate if they are Base Glyphs, Composites or Mixed Composites.
Glyphs with at least one component whose automatic alignment is disabled
in at least one master are colored gray (overrides the other colors).
"""

Font = Glyphs.font
Font.disableUpdateInterface()
baseGlyphs = []
composites = []
mixedComposites = []
emptyGlyphs = []

selectedLayers = Font.selectedLayers
selectedGlyphs = []

for layer in selectedLayers:
	if layer and layer.parent and layer.parent not in selectedGlyphs:
		selectedGlyphs.append(layer.parent)

for glyph in selectedGlyphs:
	for layer in glyph.layers:
		componentCount = len(layer.components)
		pathsCount = len(layer.paths)	
		
		# Empty Glyphs
		if componentCount == 0 and pathsCount == 0:
			emptyGlyphs.append(glyph)
		
		# Base glyphs
		elif componentCount == 0:
			baseGlyphs.append(glyph)
		else:
		# Composites
			if pathsCount == 0:
				composites.append(glyph)
		# Mixed Composites	
			else:
				mixedComposites.append(glyph)		
	
# Change glyph color						
for glyph in emptyGlyphs:
	glyph.color = None
for glyph in baseGlyphs:
	glyph.color = 6
for glyph in composites:
	glyph.color = None
for glyph in mixedComposites:
	glyph.color = 7

# Gray: any glyph with at least one component on a master layer that is
#  - set to "automatic alignment disabled", or
#  - shifted away from (0,0) WITHOUT being attached to an anchor
#    (e.g. stacked periods in colon, side-by-side guilsinglleft in guillemotleft).
# A mark sitting exactly where its _anchor meets the base anchor
# (e.g. acutecmb in aacute) counts as aligned and is not grayed.
TOLERANCE = 0.5

def transformPoint(t, x, y):
	# t = (m11, m12, m21, m22, tX, tY)
	return (t[0]*x + t[2]*y + t[4], t[1]*x + t[3]*y + t[5])

def componentSourceLayer(component, layer):
	try:
		l = component.componentLayer
		if l:
			return l
	except Exception:
		pass
	g = Font.glyphs[component.componentName]
	return g.layers[layer.associatedMasterId] if g else None

def deepAnchors(layer, depth=0):
	# Anchors of a layer including those inherited from its own components
	# (e.g. circumflexcmb_acutecmb gets _top from circumflexcmb, top from acutecmb).
	result = {}
	if depth < 8:
		for component in layer.components:
			source = componentSourceLayer(component, layer)
			if not source:
				continue
			t = tuple(component.transform)
			for name, (x, y) in deepAnchors(source, depth + 1).items():
				if name.startswith("_") and name in result:
					continue
				result[name] = transformPoint(t, x, y)
	for a in layer.anchors:
		result[a.name] = (a.position.x, a.position.y)
	return result

def pairKerning(masterId, leftName, rightName):
	"""Effective kerning between two glyphs: exceptions first, then groups."""
	left, right = Font.glyphs[leftName], Font.glyphs[rightName]
	if not left or not right:
		return 0
	leftKeys = [leftName] + (["@MMK_L_" + left.rightKerningGroup] if left.rightKerningGroup else [])
	rightKeys = [rightName] + (["@MMK_R_" + right.leftKerningGroup] if right.leftKerningGroup else [])
	for l in leftKeys:
		for r in rightKeys:
			try:
				value = Font.kerningForPair(masterId, l, r)
			except Exception:
				value = None
			if value is not None and abs(value) < 100000:  # very large = no kerning
				return value
	return 0


def offendingComponents(layer):
	problems = []
	previousEnd = None  # x where the previous component's advance width ends
	previousName = None
	available = {}  # base anchors collected from previous components, in layer coordinates
	for i, component in enumerate(layer.components):
		x, y = component.position.x, component.position.y
		t = tuple(component.transform)
		source = componentSourceLayer(component, layer)
		anchors = {}
		if source:
			for name, (ax, ay) in deepAnchors(source).items():
				anchors[name] = transformPoint(t, ax, ay)

		if component.alignment < 0:
			problems.append("%s alignment disabled" % component.componentName)
		elif x != 0 or y != 0:
			attached = False
			if i > 0:
				forced = getattr(component, "anchor", None)
				for name, (ax, ay) in anchors.items():
					if not name.startswith("_"):
						continue
					# automatic alignment is on and there is an anchor pair (_top on top…):
					# Glyphs attaches the mark itself. The stored position can lag behind
					# after a base anchor moved (until the glyph is redrawn or saved),
					# so the pair is enough; positions are not compared.
					target = forced or name[1:]
					if target in available:
						attached = True
						break
			# side by side: placed at the end of the previous component's width,
			# plus the kerning between the two (IJ, ij, fractions: one.numr + fraction + two.dnom)
			if not attached and i > 0 and previousEnd is not None and abs(y) <= TOLERANCE:
				kern = pairKerning(layer.associatedMasterId, previousName, component.componentName)
				if abs(x - previousEnd) <= TOLERANCE or abs(x - (previousEnd + kern)) <= TOLERANCE:
					attached = True
			if not attached:
				problems.append("%s at (%g,%g)" % (component.componentName, x, y))

		# this component's own anchors become available to the next ones
		for name, pos in anchors.items():
			if not name.startswith("_"):
				available[name] = pos
		previousEnd = x + (source.width * t[0] if source else 0)
		previousName = component.componentName
	return problems

report = []
for glyph in selectedGlyphs:
	masterLayers = [l for l in glyph.layers if l.isMasterLayer]
	# mixed composites (paths + components) keep their purple
	if any(l.components and l.paths for l in masterLayers):
		continue
	reasons = []
	for layer in masterLayers:
		for problem in offendingComponents(layer):
			reasons.append("%s: %s" % (layer.name, problem))
	if reasons:
		glyph.color = 10
		report.append("%s -> %s" % (glyph.name, "; ".join(reasons)))

print("Gray (%d glyphs):" % len(report))
print("\n".join(report))

Font.enableUpdateInterface()