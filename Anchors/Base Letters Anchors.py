# MenuTitle: Base Letters Anchors
# -*- coding: utf-8 -*-
from __future__ import division, print_function, unicode_literals
__doc__ = """
Step 1: opens a tab with all base letters and reports in the Macro window:
- missing anchors: top and bottom everywhere; also ogonek on A E I O U (all cases);
  no bottom needed on ogonek letters (Aogonek, uogonek, ...)
- unnecessary anchors (anything not in LEGAL_ANCHORS)
- ogonek letters whose top anchor differs from their base letter's (Aogonek vs A).
Then a floating panel walks through the steps (you can keep working in Glyphs meanwhile);
each step: Apply / Skip, then once applied Keep / Revert:
1) rename right-on-baseline → ogonek and side → top_viet
2) remove unnecessary anchors
3) add missing anchors (existing anchors are not moved)
Changed glyphs are colored orange.

Base letter = exporting Letter drawn with outlines only (no components),
except ligatures, ordinals and the names in EXCLUDE,
plus the mixed composites listed in INCLUDE (if present in the font).
"""

from GlyphsApp import Glyphs

REQUIRED_ANCHORS = ("top", "bottom")

# mixed composites (outlines + components) that still need their own anchors
INCLUDE = ("Q", "Q.sc", "ae", "ae.sc", "kgreenlandic", "dotlessi_ogonekcmb")
# outline-only letters that are not base letters
EXCLUDE_PREFIXES = ("florin",)
EXCLUDE_SUFFIXES = (".ord",)


def isBaseLetter(glyph):
	name = glyph.name
	if not glyph.export:
		return False
	if name in INCLUDE:
		return True
	if glyph.category != "Letter":
		return False
	if glyph.subCategory in ("Ligature", "Superscript"):
		return False
	if name.startswith(EXCLUDE_PREFIXES) or name.endswith(EXCLUDE_SUFFIXES):
		return False
	masterLayers = [l for l in glyph.layers if l.isMasterLayer]
	if any(l.components for l in masterLayers):
		return False
	return any(l.paths for l in masterLayers)


Font = Glyphs.font
baseLetters = [g for g in Font.glyphs if isBaseLetter(g)]

# Only anchors Klim uses; anything else on a base letter is reported
LEGAL_ANCHORS = ("top", "caron", "dot", "ogonek", "bottom", "top_ring", "top_viet", "horn")

# Vowels (all cases) also need an ogonek anchor
OGONEK_ANCHOR = "ogonek"
VOWELS = ("A", "E", "I", "O", "U")


def isVowel(name):
	base = name.split(".")[0]
	if base == "dotlessi":  # i is dotlessi + dotaccentcmb: į is built on dotlessi
		return True
	return base.upper() in VOWELS and len(base) == 1


def isOgonekGlyph(name):
	# Aogonek, aogonek, Uogonek.sc ...
	return "ogonek" in name.split(".")[0] and name.split(".")[0] != "ogonek"


def ogonekBaseName(name):
	# Aogonek -> A, aogonek.sc -> a.sc
	parts = name.split(".")
	parts[0] = parts[0].replace("ogonek", "")
	return ".".join(parts)


def anchorPosition(layer, anchorName):
	a = layer.anchors[anchorName]
	return (a.position.x, a.position.y) if a else None


def masterLayers(glyph):
	return [l for l in glyph.layers if l.isMasterLayer]


def buildReport():
	"""Masters are compatible: anchors are collected over all masters, one line per glyph."""
	missing = []     # (glyph, [anchor names])
	illegal = []     # (glyph, [anchor names])
	mismatched = []  # text lines
	for glyph in baseLetters:
		name = glyph.name
		required = list(REQUIRED_ANCHORS)
		if isOgonekGlyph(name):
			required.remove("bottom")
		if isVowel(name):
			required.append(OGONEK_ANCHOR)

		absent, extra = [], []
		topDiffers = False
		baseGlyph = Font.glyphs[ogonekBaseName(name)] if isOgonekGlyph(name) else None
		if isOgonekGlyph(name) and not baseGlyph:
			mismatched.append("%s: base letter %s not found" % (name, ogonekBaseName(name)))

		for layer in masterLayers(glyph):
			names = [a.name for a in layer.anchors]
			absent += [a for a in required if a not in names and a not in absent]
			extra += [a for a in names if a not in LEGAL_ANCHORS and a not in extra]
			if baseGlyph:
				mine = anchorPosition(layer, "top")
				theirs = anchorPosition(baseGlyph.layers[layer.associatedMasterId], "top")
				if mine and theirs and (round(mine[0]) != round(theirs[0]) or round(mine[1]) != round(theirs[1])):
					topDiffers = True

		if absent:
			missing.append((glyph, absent))
		if extra:
			illegal.append((glyph, sorted(extra)))
		if topDiffers:
			mismatched.append("%s: top differs from %s" % (name, baseGlyph.name))
	return missing, illegal, mismatched


def printReport(title):
	missing, illegal, mismatched = buildReport()
	print("\n===== %s: %d base letters =====" % (title, len(baseLetters)))
	print("\n— Missing anchors —")
	print("\n".join("%s: %s" % (g.name, ", ".join(a)) for g, a in missing) if missing else "✅ none")
	print("\n— Unnecessary anchors (not in %s) —" % ", ".join(LEGAL_ANCHORS))
	print("\n".join("%s: %s" % (g.name, ", ".join(a)) for g, a in illegal) if illegal else "✅ none")
	print("\n— Ogonek glyphs: top anchor vs base letter —")
	print("\n".join(mismatched) if mismatched else "✅ all match")
	return missing, illegal, mismatched


# ---------- review panel (non-modal: you can keep working in Glyphs) ----------

import math
import builtins
import objc
from AppKit import NSScrollView, NSView, NSButton, NSMakeRect, NSFont, NSControlSizeSmall, NSLayoutRelationGreaterThanOrEqual
from GlyphsApp import GSAnchor
from GlyphsApp.UI import Panel, Label, Button, autoLayout

ORANGE = 1

# ---------- step 1 rules: rename (new name) or remove (None) anchors ----------
# (which glyphs, old anchor name, new anchor name or None to remove)
# glyph names match with or without suffix: "A" also covers A.sc, "ogonekcmb" covers ogonekcmb.cap
RENAME_RULES = [
	(("A", "U"), "ring", "top_ring"),
	(("ringcmb",), "ring", None),
	(("L", "d", "t", "l"), "topcenter", "caron"),
	(("caroncmb",), "_topcenter", "_caron"),  # caroncmb.Slovak
	(("ogonekcmb",), "_right", "_ogonek"),
	(("ogonekcmb",), "bottom", None),
	(("ogonekcmb",), "_bottom", None),
	(("L", "l"), "mid", "dot"),
	(("dotaccentcmb",), "_mid", "_dot"),
	("MARKS", "_side", "_top_viet"),
	("MARKS", "side", "top_viet"),
	("BASE", "side", "top_viet"),
	("BASE", "right", "ogonek"),  # only when on the baseline (checked below)
]


def ruleApplies(scope, glyph):
	if scope == "MARKS":
		# combining marks only (acutecmb…), not spacing accents (acute, grave…)
		return glyph.category == "Mark" and glyph.subCategory == "Nonspacing"
	if scope == "BASE":
		return glyph in baseLetters
	return glyph.name.split(".")[0] in scope


def plannedRenames(glyph):
	"""Returns ([(layer, anchor, newName or None)], [problems]) for one glyph."""
	changes, problems = [], []
	for layer in masterLayers(glyph):
		names = [a.name for a in layer.anchors]
		done = set()
		for scope, old, new in RENAME_RULES:
			if old in done or not ruleApplies(scope, glyph):
				continue
			anchor = layer.anchors[old]
			if not anchor:
				continue
			if scope == "BASE" and old == "right" and round(anchor.position.y) != 0:
				continue  # not on the baseline: left for removal in step 2
			if new and new in names:
				problems.append("%s (%s): %s not renamed, %s already exists" % (glyph.name, layer.name, old, new))
				continue
			changes.append((layer, anchor, new))
			done.add(old)
	return changes, problems


# Glyphs whose anchors follow a base letter (only when drawn with outlines)
MATCH = {
	"Hbar": "H", "dcroat": "d", "hbar": "h", "eng": "n", "oslash": "o",
	"Eth.sc": "D.sc", "Hbar.sc": "H.sc", "Lslash.sc": "L.sc", "Tbar.sc": "T.sc",
	"Q": "O", "Q.sc": "O.sc",
	"Oslash": "O", "Oslash.sc": "O.sc",
	"dotlessi_ogonekcmb": "dotlessi",  # į: top from dotlessi (no bottom needed, like the ogonek letters)
}


def matchBaseName(glyph):
	# only when decomposed: a glyph still built with components (e.g. Q = O + tail) keeps its own anchors
	if any(l.components for l in masterLayers(glyph)):
		return None
	if glyph.name in MATCH:
		return MATCH[glyph.name]
	if isOgonekGlyph(glyph.name):
		return ogonekBaseName(glyph.name)
	return None


_shiftCache = {}


def outlineShift(glyph, baseName, masterId):
	"""Horizontal shift of the shared outline between a glyph and its base letter
	(Hbar vs H: different spacing / LSB moves the whole H shape). Found by matching
	nodes at the same height and taking the most common x difference.
	Returns None when the outlines have too little in common to tell."""
	key = (glyph.name, masterId)
	if key in _shiftCache:
		return _shiftCache[key]
	from collections import Counter

	def points(layer):
		decomposed = layer.copyDecomposedLayer()
		return [(n.position.x, n.position.y) for p in decomposed.paths for n in p.nodes]
	mine = points(glyph.layers[masterId])
	theirs = points(Font.glyphs[baseName].layers[masterId])
	votes = Counter()
	for bx, by in theirs:
		for gx, gy in mine:
			if abs(gy - by) <= 1.5:
				votes[round(gx - bx)] += 1
	result = None
	if votes:
		best = max(votes, key=lambda d: votes[d - 1] + votes[d] + votes[d + 1])
		score = votes[best - 1] + votes[best] + votes[best + 1]
		if score >= 0.4 * len(theirs):
			result = (votes[best - 1] * (best - 1) + votes[best] * best + votes[best + 1] * (best + 1)) / float(score)
	_shiftCache[key] = result
	return result


def letterCase(glyph):
	if ".sc" in glyph.name:
		return "sc"
	try:
		if glyph.case == 1:
			return "upper"
		if glyph.case == 2:
			return "lower"
	except Exception:
		pass
	return "upper" if glyph.name[:1].isupper() else "lower"


def _ownZoneSize(master, metric):
	position = metric(master)
	try:
		for z in master.alignmentZones:
			if round(z.position) == round(position) and z.size:
				return z.size
	except Exception:
		pass
	return None


def zoneSize(master, metric, default):
	"""Overshoot at a metric (e.g. lambda m: m.xHeight) in this master.
	If this master has none, use the value from another master that has one."""
	size = _ownZoneSize(master, metric)
	if size is None:
		for other in Font.masters:
			size = _ownZoneSize(other, metric)
			if size is not None:
				break
	return size if size is not None else default


def existingAnchor(glyphName, masterId, anchorName):
	g = Font.glyphs[glyphName]
	if not g:
		return None
	a = g.layers[masterId].anchors[anchorName]
	return (a.position.x, a.position.y) if a else None


planned = {}  # (glyph name, master id, anchor) -> (x, y) added in this step


def anchorAt(glyphName, masterId, anchorName):
	return existingAnchor(glyphName, masterId, anchorName) or planned.get((glyphName, masterId, anchorName))


def ruleY(glyph, layer, anchorName):
	master = layer.master
	b = layer.bounds
	bottom, top = b.origin.y, b.origin.y + b.size.height
	case = letterCase(glyph)
	if anchorName == "ogonek":
		return 0
	if anchorName == "bottom":
		if glyph.name.split(".")[0] in BOTTOM_ON_BASELINE:
			return 0  # y: dot below sits on the baseline (Vietnamese ỵ)
		# below the baseline overshoot zone AND deeper than half the descender:
		# a real descender (p, J, Q tail), not a slash dipping under the baseline (Ø)
		baselineOvershoot = zoneSize(master, lambda m: 0, -15)
		hasDescender = bottom < baselineOvershoot - 1 and bottom < master.descender / 2.0
		return master.descender if hasDescender else 0
	# top
	if glyph.name.split(".")[0] in BBOX_TOP:
		return round(top)  # t: top of the bounding box
	if case == "upper":
		return master.capHeight
	if case == "sc":
		ref = anchorAt("E.sc", master.id, "top")
		if ref:
			return ref[1]
		print("⚠️ E.sc has no top anchor in %s: using small cap outline height" % master.name)
		return round(top)
	# ascender = outline goes above the x-height overshoot zone
	# (zone taken from another master if this one has none)
	# ascender = above the x-height overshoot AND above halfway to the ascender line
	xHeightOvershoot = zoneSize(master, lambda m: m.xHeight, 15)
	hasAscender = top > master.xHeight + xHeightOvershoot + 1 and top > (master.xHeight + master.ascender) / 2.0
	if glyph.name.split(".")[0] in ("ohorn", "uhorn"):
		hasAscender = False  # the horn of ơ ư can reach above halfway, it is not an ascender
	if not hasAscender:
		return master.xHeight
	lTop = anchorAt("l", master.id, "top")
	if lTop and round(lTop[1]) != round(master.capHeight):
		return lTop[1]
	return master.xHeight


# bottom always on the baseline, even with a descender (Vietnamese ỵ)
BOTTOM_ON_BASELINE = ("y",)
# bottom centered on the single stem standing on the baseline (also for .sc)
BOTTOM_ON_STEM = ("F", "P", "f", "r")


def isStemBottomLetter(name):
	return name.split(".")[0] in BOTTOM_ON_STEM

# ogonek on the rightmost crossing of the outline with the baseline
OGONEK_ON_BASELINE_CROSSING = ("O", "U", "e", "O.sc", "U.sc")
# top centered on the vertical stem (also for .sc); t: also on top of the bounding box
STEM_TOP = ("t", "L", "J", "dotlessj")
BBOX_TOP = ("t",)
# top roughly centered on the top horizontal stroke (only moved when off by more than CENTER_TOLERANCE)
TOP_BAR = ("AE", "AE.sc")
# step 4: propose centering a top anchor when it is off by more than this share of the outline width
CENTER_TOLERANCE = 0.10


def isStemTopLetter(name):
	return name.split(".")[0] in STEM_TOP


# step 4 ignores differences up to this many units (rounding)
ROUNDING = 1.5

# top exactly centered on the outline (wide letters where the 10% tolerance is too loose)
TOP_CENTERED = ("ae",)


def hasOwnTopRule(name):
	return isStemTopLetter(name) or name in TOP_BAR or name.split(".")[0] in TOP_CENTERED or "top" in MIDDLE_STEM.get(name, ())


# anchors centered on the middle stem
MIDDLE_STEM = {
	"OE": ("top", "bottom"),
	"OE.sc": ("top", "bottom"),
	"AE": ("bottom",),
	"AE.sc": ("bottom",),
}


def crossings(layer, y):
	hits = layer.intersectionsBetweenPoints((-2000, y), (layer.width + 2000, y), components=True)
	return sorted(p.x for p in list(hits)[1:-1])


_centerCache = {}


def outlineCenterX(layer, y):
	"""Horizontal center of the outline at height y.
	Upright: center of the bounding box.
	Italic: the outline is de-slanted first (bounding box measured along the italic angle),
	then its center is slanted back to height y. The plain bounding box of a slanted
	letter is skewed by its ascenders / descenders / serifs and is not accurate."""
	angle = layer.master.italicAngle or 0
	if not angle:
		b = layer.bounds
		return b.origin.x + b.size.width / 2.0
	t = math.tan(math.radians(angle))
	key = (layer.parent.name, layer.layerId)
	if key not in _centerCache:
		copy = layer.copyDecomposedLayer()
		copy.applyTransform((1, 0, -t, 1, 0, 0))  # x' = x - y·tan(angle)
		b = copy.bounds
		_centerCache[key] = b.origin.x + b.size.width / 2.0
	return _centerCache[key] + y * t


def italicShift(layer, fromY, toY):
	angle = layer.master.italicAngle or 0
	return (toY - fromY) * math.tan(math.radians(angle))


def specialX(layer, y, anchorName):
	"""x for the special rules, or None."""
	name = layer.parent.name
	if anchorName == "ogonek" and name in OGONEK_ON_BASELINE_CROSSING:
		xs = crossings(layer, 0)
		if xs:
			return xs[-1]
	if anchorName == "top" and isStemTopLetter(name):
		b = layer.bounds
		my = b.origin.y + b.size.height * 0.6  # in the stem, above J's hook
		xs = crossings(layer, my)
		if len(xs) >= 2:
			return (xs[0] + xs[1]) / 2.0 + italicShift(layer, my, y)
	if anchorName == "top" and name in TOP_BAR:
		b = layer.bounds
		my = b.origin.y + b.size.height * 0.97  # just under the top edge
		xs = crossings(layer, my)
		if len(xs) >= 2:
			return (xs[0] + xs[-1]) / 2.0 + italicShift(layer, my, y)
	if anchorName == "top" and name.split(".")[0] in TOP_CENTERED:
		return outlineCenterX(layer, y)
	if anchorName == "bottom" and isStemBottomLetter(name):
		b = layer.bounds
		my = b.origin.y + b.size.height * 0.25  # in the stem, above the serifs
		xs = crossings(layer, my)
		if len(xs) >= 2:
			return (xs[0] + xs[1]) / 2.0 + italicShift(layer, my, y)
	if anchorName in MIDDLE_STEM.get(name, ()):
		b = layer.bounds
		for f in (0.25, 0.75):  # between the E arms
			my = b.origin.y + b.size.height * f
			xs = crossings(layer, my)
			if len(xs) >= 4:
				return (xs[2] + xs[3]) / 2.0 + italicShift(layer, my, y)
	return None


def ruleX(layer, y, anchorName):
	x = specialX(layer, y, anchorName)
	if x is not None:
		return x
	x = outlineCenterX(layer, y)
	if anchorName == "ogonek":
		x += 20
	return x


def plannedAdditions():
	"""Base letters first, then the glyphs that follow a base letter."""
	missing, _, _ = buildReport()
	ordered = sorted(missing, key=lambda item: matchBaseName(item[0]) is not None)
	additions = []  # (glyph, layer, name, x, y, source)
	for glyph, names in ordered:
		baseName = matchBaseName(glyph)
		for layer in masterLayers(glyph):
			for name in names:
				if layer.anchors[name]:
					continue
				y = ruleY(glyph, layer, name)
				x = ruleX(layer, y, name)
				source = "rule"
				if baseName:
					ref = anchorAt(baseName, layer.associatedMasterId, name)
					shift = outlineShift(glyph, baseName, layer.associatedMasterId)
					# top always follows the base letter; bottom only if on the same line
					if ref and shift is not None and (name == "top" or round(ref[1]) == round(y)):
						x, y = ref[0] + shift, ref[1]
						source = "from " + baseName + (" %+d" % round(shift) if round(shift) else "")
				x, y = round(x), round(y)
				planned[(glyph.name, layer.associatedMasterId, name)] = (x, y)
				additions.append((glyph, layer, name, x, y, source))
	return additions


def plannedMoves():
	moves = []  # (glyph, layer, anchor, (x, y), baseName)
	# special rules: ogonek on the baseline crossing (O U e O.sc U.sc), Œ anchors on the middle stem
	for glyph in baseLetters:
		if glyph.name not in OGONEK_ON_BASELINE_CROSSING and glyph.name not in MIDDLE_STEM and not hasOwnTopRule(glyph.name) and not isStemBottomLetter(glyph.name):
			continue
		for layer in masterLayers(glyph):
			for anchor in layer.anchors:
				x = specialX(layer, anchor.position.y, anchor.name)
				if x is not None and abs(x - anchor.position.x) > ROUNDING:
					if anchor.name == "top" and glyph.name in TOP_BAR:
						# Æ: roughly centered is enough
						if abs(anchor.position.x - x) <= CENTER_TOLERANCE * layer.bounds.size.width:
							continue
					why = {"ogonek": "baseline crossing"}.get(anchor.name, "top bar" if glyph.name in TOP_BAR else "stem")
					if anchor.name == "top" and glyph.name.split(".")[0] in TOP_CENTERED:
						why = "centered"
					moves.append((glyph, layer, anchor, (round(x), round(anchor.position.y)), why))

	# heights: top / bottom / ogonek not at the height the rules give (x is kept)
	planned.clear()
	index = {(g.name, l.layerId, a.name): i for i, (g, l, a, pos, why) in enumerate(moves)}
	for glyph in baseLetters:
		if matchBaseName(glyph):
			continue  # these follow their base letter
		for layer in masterLayers(glyph):
			for anchor in layer.anchors:
				if anchor.name not in ("top", "bottom", "ogonek"):
					continue
				y = round(ruleY(glyph, layer, anchor.name))
				if abs(y - anchor.position.y) <= ROUNDING:
					continue
				key = (glyph.name, layer.layerId, anchor.name)
				if key in index:
					g, l, a, pos, why = moves[index[key]]
					moves[index[key]] = (g, l, a, (pos[0], y), why + " + height")
				else:
					moves.append((glyph, layer, anchor, (round(anchor.position.x), y), "height"))
					index[key] = len(moves) - 1

	# top and bottom roughly centered on the outline: more than CENTER_TOLERANCE of the width off → center it
	# (skipped where an own rule places the anchor: stems, middle stems, Æ top stroke, y bottom on the baseline)
	def hasOwnRule(name, anchorName):
		if anchorName == "top":
			return hasOwnTopRule(name)
		return (isStemBottomLetter(name) or "bottom" in MIDDLE_STEM.get(name, ())
			or name.split(".")[0] in BOTTOM_ON_BASELINE)

	for glyph in baseLetters:
		if matchBaseName(glyph):
			continue
		for anchorName in ("top", "bottom"):
			if hasOwnRule(glyph.name, anchorName):
				continue
			for layer in masterLayers(glyph):
				anchor = layer.anchors[anchorName]
				if not anchor:
					continue
				key = (glyph.name, layer.layerId, anchorName)
				y = moves[index[key]][3][1] if key in index else anchor.position.y
				b = layer.bounds
				cx = outlineCenterX(layer, y)
				off = abs(anchor.position.x - cx)
				if off <= CENTER_TOLERANCE * b.size.width:
					continue
				if key in index:
					g, l, a, pos, why = moves[index[key]]
					moves[index[key]] = (g, l, a, (round(cx), pos[1]), why + " + centered")
				else:
					moves.append((glyph, layer, anchor, (round(cx), round(y)), "centered (%d%% off)" % round(100 * off / b.size.width)))

	# last: glyphs that follow a base letter (Hbar, hbar, eng, Aogonek…) copy the base letter's
	# position AFTER its own moves in this step (h's bottom centered → hbar follows the new position)
	targets = {(g.name, l.associatedMasterId, a.name): pos for g, l, a, pos, why in moves}
	for glyph in baseLetters:  # outline-only glyphs (decomposed)
		baseName = matchBaseName(glyph)
		if not baseName or not Font.glyphs[baseName]:
			continue
		names = ["top"] if isOgonekGlyph(glyph.name) else ["top", "bottom"]
		for layer in masterLayers(glyph):
			for name in names:
				mine = layer.anchors[name]
				ref = targets.get((baseName, layer.associatedMasterId, name)) or existingAnchor(baseName, layer.associatedMasterId, name)
				if not mine or not ref:
					continue
				shift = outlineShift(glyph, baseName, layer.associatedMasterId)
				if shift is None:
					print("⚠️ %s (%s): outline too different from %s to match anchors" % (glyph.name, layer.name, baseName))
					continue
				ref = (ref[0] + shift, ref[1])
				# bottom only follows the base letter when it sits on the same line (eng keeps its descender)
				if name == "bottom" and round(mine.position.y) != round(ref[1]):
					continue
				if abs(mine.position.x - ref[0]) > ROUNDING or abs(mine.position.y - ref[1]) > ROUNDING:
					moves.append((glyph, layer, mine, (round(ref[0]), round(ref[1])),
						"like " + baseName + (" %+d (spacing)" % round(shift) if round(shift) else "")))
	return moves



# ---------- steps: each returns (intro, items, notes, nothing text, apply label) ----------
# items = [(line, glyph, apply function)]: one line in the panel = one change you can delete

def stepRename():
	items, notes = [], []
	for glyph in Font.glyphs:
		changes, problems = plannedRenames(glyph)
		notes += problems
		if not changes:
			continue
		pairs = sorted(set(("%s → %s" % (a.name, n)) if n else ("remove %s" % a.name) for _, a, n in changes))

		def apply(changes=changes):
			for layer, anchor, newName in changes:
				if newName:
					anchor.name = newName
				else:
					del layer.anchors[anchor.name]
		items.append(("%s: %s" % (glyph.name, ", ".join(pairs)), glyph, apply))
	if notes:
		notes = ["Not renamed:"] + notes
	return ("Rename / remove anchors (all glyphs, marks included): ring → top_ring (A U), topcenter → caron, "
		"mid → dot, side → top_viet, right on the baseline → ogonek, _right → _ogonek (ogonekcmb)…",
		items, notes, "no anchor to rename", "Rename")


def stepRemove():
	_, illegal, _ = buildReport()
	items = []
	for glyph, extra in illegal:
		def apply(glyph=glyph, extra=extra):
			for layer in masterLayers(glyph):
				for name in extra:
					if layer.anchors[name]:
						del layer.anchors[name]
		items.append(("%s: %s" % (glyph.name, ", ".join(extra)), glyph, apply))
	return ("Only %s are kept on base letters. Deleted in every master:" % ", ".join(LEGAL_ANCHORS),
		items, [], "base letters only use legal anchors", "Remove")


def stepAdd():
	planned.clear()
	items = []
	for glyph, layer, name, x, y, source in plannedAdditions():
		def apply(layer=layer, name=name, x=x, y=y):
			layer.anchors.append(GSAnchor(name, (x, y)))
		line = "%s (%s): %s at (%d, %d)%s" % (glyph.name, layer.name, name, x, y, "" if source == "rule" else "  [" + source + "]")
		items.append((line, glyph, apply))
	return ("Only missing anchors are added; existing anchors are not moved.",
		items, [], "every base letter has its required anchors", "Add")


def stepMatch():
	items = []
	for glyph, layer, anchor, pos, why in plannedMoves():
		def apply(anchor=anchor, pos=pos):
			anchor.position = pos
		line = "%s (%s): %s (%g, %g) → (%d, %d) %s" % (
			glyph.name, layer.name, anchor.name, anchor.position.x, anchor.position.y, pos[0], pos[1], why)
		items.append((line, glyph, apply))
	intro = ("Follow the base letter (ogonek letters, Hbar, eng…), ogonek on the baseline crossing (O U e), "
		"Œ Æ on the middle stem, and top / bottom / ogonek at the height of the rules (x kept).")
	return (intro, items, [], "existing anchors already follow the rules", "Move")


STEPS = [
	("Rename anchors", stepRename),
	("Remove unnecessary anchors", stepRemove),
	("Add missing anchors", stepAdd),
	("Move existing anchors", stepMatch),
]


try:
	FlippedView = objc.lookUpClass("KlimFlippedView")
except objc.nosuchclass_error:
	class KlimFlippedView(NSView):
		def isFlipped(self):
			return True
	FlippedView = KlimFlippedView

ROW_HEIGHT = 24


class Workflow(object):
	"""One floating panel that walks through the steps, with a checklist per glyph.
	review  → check glyphs, [Show] to inspect, [Apply] checked / [Skip] step
	applied → check glyphs to revert, [Show], [Revert checked] / [Continue] (keeps the rest)
	Steps with nothing to do are skipped and listed in the next prompt.
	The panel closes by itself at the end.
	"""

	def __init__(self):
		self.index = -1
		self.state = None
		self.snapshot = {}
		self.entries = []      # [(glyph, [lines], [apply functions])]
		self.checkboxes = []
		self.nothingDone = []
		self.buildPanel()
		self.nextStep()

	# ---------- panel ----------

	def buildPanel(self):
		w = Panel(title="Base Letters Anchors", frame=NSMakeRect(200, 200, 600, 460))
		w.setHidesOnDeactivate_(False)
		w.setFloatingPanel_(True)
		self.title = Label(text="")
		self.title.setFont_(NSFont.boldSystemFontOfSize_(13))
		self.intro = Label(text="", wrapps=True, sizeStyle=NSControlSizeSmall)
		for view in (self.title, self.intro):
			w.add(view)
			view.setPreferredMaxLayoutWidth_(648)
			view.setContentCompressionResistancePriority_forOrientation_(250, 0)
			view.setLineBreakMode_(0)
			view.cell().setWraps_(True)
		self.intro.setMaximumNumberOfLines_(0)
		# panel never narrower than 640 (labels wrap instead of squeezing the list)
		autoLayout(w.contentView().widthAnchor(), None, 640, relation=NSLayoutRelationGreaterThanOrEqual)
		w.setContentMinSize_((640, 460))
		autoLayout(self.title.top, w.top, 14)
		autoLayout(self.title.left, w.left, 16)
		autoLayout(self.title.right, w.right, -16)
		autoLayout(self.intro.top, self.title.bottom, 6)
		autoLayout(self.intro.left, w.left, 16)
		autoLayout(self.intro.right, w.right, -16)

		self.scroll = NSScrollView.alloc().initWithFrame_(NSMakeRect(0, 0, 568, 260))
		self.scroll.setTranslatesAutoresizingMaskIntoConstraints_(False)
		self.scroll.setHasVerticalScroller_(True)
		self.scroll.setBorderType_(1)
		self.listView = FlippedView.alloc().initWithFrame_(NSMakeRect(0, 0, 568, 260))
		self.listView.setAutoresizingMask_(2)  # width sizable
		self.scroll.setDocumentView_(self.listView)
		w.add(self.scroll)
		autoLayout(self.scroll.topAnchor(), self.intro.bottom, 10)
		autoLayout(self.scroll.leadingAnchor(), w.left, 16)
		autoLayout(self.scroll.trailingAnchor(), w.right, -16)
		autoLayout(self.scroll.heightAnchor(), None, 200, relation=NSLayoutRelationGreaterThanOrEqual)

		self.allButton = Button("Select all", callback=self.selectAll, sizeStyle=NSControlSizeSmall)
		self.noneButton = Button("Deselect all", callback=self.selectNone, sizeStyle=NSControlSizeSmall)
		self.showButton = Button("Show", callback=self.show, sizeStyle=NSControlSizeSmall)
		self.secondary = Button("Skip", callback=self.secondaryAction)
		self.primary = Button("Apply", callback=self.primaryAction)
		self.primary.setKeyEquivalent_("\r")
		for b in (self.allButton, self.noneButton, self.showButton, self.secondary, self.primary):
			w.add(b)
			autoLayout(b.top, self.scroll.bottomAnchor(), 12)
			autoLayout(b.bottom, w.bottom, -14)
		autoLayout(self.allButton.left, w.left, 16)
		autoLayout(self.noneButton.left, self.allButton.right, 6)
		autoLayout(self.showButton.left, self.noneButton.right, 6)
		autoLayout(self.primary.right, w.right, -16)
		autoLayout(self.secondary.right, self.primary.left, -8)
		self.window = w
		w.setContentSize_((680, 520))
		w.open()
		w.makeKeyWindow()

	def fillList(self, entries, checked):
		for box in self.checkboxes:
			box.removeFromSuperview()
		self.checkboxes = []
		self.window.layoutIfNeeded()  # real width of the list before placing the rows
		width = self.scroll.contentSize().width
		self.listView.setFrame_(NSMakeRect(0, 0, width, max(len(entries) * ROW_HEIGHT + 12, self.scroll.contentSize().height)))
		for i, (glyph, lines, applies) in enumerate(entries):
			short = "; ".join(l.split(": ", 1)[-1] for l in lines)
			box = NSButton.checkboxWithTitle_target_action_("%s  —  %s" % (glyph.name, short), None, None)
			box.setFrame_(NSMakeRect(12, 6 + i * ROW_HEIGHT, width - 24, ROW_HEIGHT - 2))
			box.setAutoresizingMask_(2)
			box.cell().setLineBreakMode_(4)  # truncate tail, full text in the tooltip
			box.setToolTip_("\n".join(lines))
			box.setState_(1 if checked else 0)
			self.listView.addSubview_(box)
			self.checkboxes.append(box)

	def setTexts(self, title, intro, primary, secondary):
		self.title.setStringValue_(title)
		self.intro.setStringValue_(intro)
		self.primary.setTitle_(primary)
		self.secondary.setTitle_(secondary)

	def checkedEntries(self):
		return [e for e, box in zip(self.entries, self.checkboxes) if box.state()]

	def selectAll(self, sender):
		for box in self.checkboxes:
			box.setState_(1)

	def selectNone(self, sender):
		for box in self.checkboxes:
			box.setState_(0)

	def show(self, sender):
		"""Open a tab with the checked glyphs (all listed glyphs if none is checked)."""
		glyphs = [g for g, _, _ in (self.checkedEntries() or self.entries)]
		if glyphs:
			Font.newTab("".join("/" + g.name for g in glyphs))

	# ---------- flow ----------

	def continueLabel(self):
		return "Done" if self.index >= len(STEPS) - 1 else "Continue"

	def stepTitle(self):
		return "%d/%d %s" % (self.index + 1, len(STEPS), STEPS[self.index][0])

	def skippedNote(self):
		if not self.nothingDone:
			return ""
		note = "Nothing to do in: " + "; ".join(self.nothingDone) + "\n"
		self.nothingDone = []
		return note

	def nextStep(self):
		while True:
			self.index += 1
			if self.index >= len(STEPS):
				self.finish()
				return
			intro, items, notes, nothing, applyLabel = STEPS[self.index][1]()
			if items:
				break
			self.nothingDone.append("%s (%s)" % (self.stepTitle(), nothing))
			print("— %s: nothing to do (%s)" % (self.stepTitle(), nothing))
		# group the changes per glyph
		self.entries = []
		byGlyph = {}
		for line, glyph, apply in items:
			if glyph.name not in byGlyph:
				byGlyph[glyph.name] = (glyph, [], [])
				self.entries.append(byGlyph[glyph.name])
			byGlyph[glyph.name][1].append(line)
			byGlyph[glyph.name][2].append(apply)
		if notes:
			print("\n".join(notes))
		self.state = "review"
		self.fillList(self.entries, checked=True)
		self.setTexts(self.stepTitle(),
			self.skippedNote() + intro + "\nUncheck glyphs to leave them out; hover a line for details. Changed glyphs are colored orange.",
			applyLabel + " checked", "Skip step")

	def primaryAction(self, sender):
		if self.state == "review":
			chosen = self.checkedEntries()
			if not chosen:
				print("⏭ %s: nothing checked, skipped" % self.stepTitle())
				self.nextStep()
				return
			self.entries = chosen
			self.applyChanges()
			self.state = "applied"
			self.fillList(self.entries, checked=False)
			self.show(None)
			self.setTexts(self.stepTitle() + ": applied",
				"Changes are in the font. Check them freely, check the glyphs you want to undo and click Revert checked. "
				"%s keeps the rest." % self.continueLabel(), self.continueLabel(), "Revert checked")
		elif self.state == "applied":
			kept = [g.name for g, _, _ in self.entries]
			print("✅ %s: kept (%d glyphs, orange): %s" % (self.stepTitle(), len(kept), ", ".join(kept)))
			self.nextStep()

	def secondaryAction(self, sender):
		if self.state == "review":
			print("⏭ %s: skipped" % self.stepTitle())
			self.nextStep()
		elif self.state == "applied":
			toRevert = self.checkedEntries()
			if not toRevert:
				return
			for glyph, _, _ in toRevert:
				self.revert(glyph)
			names = [g.name for g, _, _ in toRevert]
			print("↩️ %s: reverted %s" % (self.stepTitle(), ", ".join(names)))
			self.entries = [e for e in self.entries if e[0].name not in names]
			if not self.entries:
				self.nextStep()
				return
			self.fillList(self.entries, checked=False)

	def applyChanges(self):
		self.snapshot = {}
		for glyph, lines, applies in self.entries:
			self.snapshot[glyph.name] = (glyph.color, {l.layerId: [a.copy() for a in l.anchors] for l in masterLayers(glyph)})
			glyph.beginUndo()
			for apply in applies:
				apply()
			glyph.color = ORANGE
			glyph.endUndo()
		Glyphs.redraw()

	def revert(self, glyph):
		color, layers = self.snapshot[glyph.name]
		glyph.color = color
		for layer in masterLayers(glyph):
			for name in [a.name for a in layer.anchors]:
				del layer.anchors[name]
			for a in layers.get(layer.layerId, []):
				layer.anchors.append(a)
		Glyphs.redraw()

	def finish(self):
		note = self.skippedNote()
		if note:
			print(note.strip())
		printReport("Report after changes")
		self.close()

	def close(self):
		self.window.close()
		builtins._klimBaseLettersAnchors = None


Font.newTab("".join("/" + g.name for g in baseLetters))
Glyphs.clearLog()
# report still goes to the Macro window, which stays closed (the panel shows the work)
printReport("Report")

# close a panel left open by a previous run, keep a reference so the panel stays alive
previous = getattr(builtins, "_klimBaseLettersAnchors", None)
if previous:
	try:
		previous.window.close()
	except Exception:
		pass
builtins._klimBaseLettersAnchors = Workflow()
