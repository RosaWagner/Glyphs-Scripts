# MenuTitle: Find Missing Extremes
# -*- coding: utf-8 -*-
from __future__ import division, print_function, unicode_literals
__doc__ = """
Finds curves that run past an extremum without a node on it and shows the glyphs in a tab:
- line "vertical:": missing node on a vertical tangent (x extreme, handles above and below)
- line "horizontal:": missing node on a horizontal tangent (y extreme, handles left and right)
A floating panel stays open: fix glyphs, press Update, and the same tab is refreshed
so fixed glyphs drop out (untick "Reuse tab" to get a new tab each time).
Checks master and brace/bracket layers (paths only, components are skipped).
Each glyph is shown in the master (or brace/bracket layer) where the extreme is missing.
Details (master, position, bulge) go to the Macro window.
"""

import math
import time
import builtins
from GlyphsApp import Glyphs, GSControlLayer
from GlyphsApp.UI import Panel, Label, Button, autoLayout
from AppKit import NSButton, NSTextField, NSMakeRect, NSFont, NSControlSizeSmall, NSLayoutRelationGreaterThanOrEqual

try:
	from GlyphsApp import GSCURVE, GSOFFCURVE
except ImportError:
	GSCURVE, GSOFFCURVE = "curve", "offcurve"

VERSION = "0.4.0"  # major.minor.patch — bump with every change: patch = fix, minor = new option / behaviour
PREFIX = "com.klim.FindMissingExtremes."
LABEL_V = "vertical: "
LABEL_H = "horizontal: "
LABEL_NONE = "no missing extremes"
T_EPS = 1e-6


# ---------- geometry ----------

def cubic(a, b, c, d, t):
	mt = 1 - t
	return mt * mt * mt * a + 3 * mt * mt * t * b + 3 * mt * t * t * c + t * t * t * d


def extremeTs(a, b, c, d):
	"""t values strictly inside (0, 1) where the cubic's derivative on this axis is 0."""
	A = -a + 3 * b - 3 * c + d
	B = 2 * (a - 2 * b + c)
	C = b - a
	ts = []
	if abs(A) < 1e-9:
		if abs(B) > 1e-9:
			ts.append(-C / B)
	else:
		disc = B * B - 4 * A * C
		if disc < 0:
			return []
		r = math.sqrt(disc)
		ts = [(-B + r) / (2 * A), (-B - r) / (2 * A)]
	return [t for t in ts if T_EPS < t < 1 - T_EPS]


def missingOnAxis(values, tolerance):
	"""[(t, bulge)] where the curve goes further than its end nodes by more than tolerance."""
	a, b, c, d = values
	hits = []
	for t in extremeTs(a, b, c, d):
		v = cubic(a, b, c, d, t)
		bulge = max(v - max(a, d), min(a, d) - v)
		if bulge > tolerance:
			hits.append((t, bulge))
	return hits


def layerProblems(layer, tolerance, checkV, checkH, slant):
	"""Lists of (x, y, bulge) for missing vertical / horizontal extremes on one layer."""
	vertical, horizontal = [], []
	for path in layer.paths:
		nodes = list(path.nodes)
		for i, node in enumerate(nodes):
			if node.type != GSCURVE:
				continue
			if not path.closed and i < 3:
				continue
			segment = (nodes[i - 3], nodes[i - 2], nodes[i - 1], node)
			if segment[1].type != GSOFFCURVE or segment[2].type != GSOFFCURVE:
				continue
			xs = [n.position.x for n in segment]
			ys = [n.position.y for n in segment]
			if checkV:
				# italic option: measure along the italic angle (de-slanted x)
				axis = [x - y * slant for x, y in zip(xs, ys)] if slant else xs
				for t, bulge in missingOnAxis(axis, tolerance):
					vertical.append((cubic(*(xs + [t])), cubic(*(ys + [t])), bulge))
			if checkH:
				for t, bulge in missingOnAxis(ys, tolerance):
					horizontal.append((cubic(*(xs + [t])), cubic(*(ys + [t])), bulge))
	return vertical, horizontal


def scanFont(font, settings):
	if settings["selected"]:
		glyphs = []
		for layer in font.selectedLayers or []:
			if layer and layer.parent and layer.parent not in glyphs:
				glyphs.append(layer.parent)
	else:
		glyphs = list(font.glyphs)
	vGlyphs, hGlyphs, vLayers, hLayers, log = [], [], [], [], []
	for glyph in glyphs:
		if settings["exporting"] and not glyph.export:
			continue
		foundV = foundH = False
		for layer in glyph.layers:
			if not (layer.isMasterLayer or layer.isSpecialLayer) or not layer.paths:
				continue
			slant = 0
			if settings["italic"]:
				master = layer.associatedFontMaster()
				if master and master.italicAngle:
					slant = math.tan(math.radians(master.italicAngle))
			v, h = layerProblems(layer, settings["tolerance"], settings["vertical"], settings["horizontal"], slant)
			for kind, hits in (("vertical", v), ("horizontal", h)):
				for x, y, bulge in hits:
					log.append("%-20s %-24s %-10s at (%d, %d), bulge %.1f" % (glyph.name, layer.name, kind, round(x), round(y), bulge))
			if v:
				vLayers.append(layer)
			if h:
				hLayers.append(layer)
			foundV = foundV or bool(v)
			foundH = foundH or bool(h)
		if foundV:
			vGlyphs.append(glyph)
		if foundH:
			hGlyphs.append(glyph)
	return vGlyphs, hGlyphs, vLayers, hLayers, log


def charLayers(font, text, masterId):
	"""Layers of the current master for a plain-text label."""
	layers = []
	for ch in text:
		glyph = None
		try:
			glyph = font.glyphForUnicode_("%04X" % ord(ch))
		except Exception:
			pass
		if glyph is None:
			glyph = font.glyphs[ch]
		if glyph is not None:
			layers.append(glyph.layers[masterId])
	return layers


def tabLayers(font, lines, emptyLabel):
	"""lines: [(label, [layers])]. Each problem glyph is shown in the master
	(or brace/bracket layer) where the problem is, once per affected layer."""
	masterId = font.selectedFontMaster.id
	layers = []
	for label, lineLayers in lines:
		if not lineLayers:
			continue
		if layers:
			layers += [GSControlLayer.newline(), GSControlLayer.newline()]
		layers += charLayers(font, label, masterId) + lineLayers
	return layers or charLayers(font, emptyLabel, masterId)


def showInTab(font, tab, layers):
	if tab is None:
		tab = font.newTab()
	tab.layers = layers
	font.currentTab = tab
	return tab


def focusFont(font):
	"""Give keyboard focus back to the font window, so the panel never keeps it:
	other scripts run by shortcut (e.g. CurveEQ Balance Handles) then act on the
	edit view as usual."""
	try:
		font.parent.windowControllers()[0].window().makeKeyAndOrderFront_(None)
	except Exception:
		pass


def isResultTab(tab):
	try:
		text = tab.text or ""
	except Exception:
		return False
	return text.startswith(LABEL_V.strip()) or text.startswith(LABEL_H.strip()) or text.startswith(LABEL_NONE)


# ---------- panel ----------

def pref(key, default):
	value = Glyphs.defaults[PREFIX + key]
	return default if value is None else value


class FindMissingExtremes(object):

	def __init__(self):
		self.version = VERSION
		self.tab = None
		self.build()
		self.update(None)

	def checkbox(self, title, key, default, above):
		box = NSButton.checkboxWithTitle_target_action_(title, None, None)
		box.setTranslatesAutoresizingMaskIntoConstraints_(False)
		box.setState_(1 if pref(key, default) else 0)
		self.window.add(box)
		autoLayout(box.topAnchor(), above, 8)
		autoLayout(box.leadingAnchor(), self.window.left, 16)
		self.boxes[key] = box
		return box.bottomAnchor()

	def build(self):
		w = Panel(title="Find Missing Extremes %s" % VERSION, frame=NSMakeRect(200, 200, 380, 320))
		w.setHidesOnDeactivate_(False)
		w.setFloatingPanel_(True)
		# only take keyboard focus when a text field is clicked, not for checkboxes / buttons
		w.setBecomesKeyOnlyIfNeeded_(True)
		self.window = w
		self.boxes = {}
		autoLayout(w.contentView().widthAnchor(), None, 360, relation=NSLayoutRelationGreaterThanOrEqual)

		title = Label(text="Check for missing extremes on")
		title.setFont_(NSFont.boldSystemFontOfSize_(12))
		w.add(title)
		autoLayout(title.top, w.top, 14)
		autoLayout(title.left, w.left, 16)

		below = title.bottom
		below = self.checkbox("Vertical stems (x extreme, handles above/below)", "vertical", True, below)
		below = self.checkbox("Horizontal stems (y extreme, handles left/right)", "horizontal", True, below)
		below = self.checkbox("Italic masters: vertical extremes along the italic angle", "italic", False, below)
		below = self.checkbox("Selected glyphs only", "selected", False, below)
		below = self.checkbox("Exporting glyphs only", "exporting", True, below)
		below = self.checkbox("Reuse tab (refresh the result tab)", "reuse", True, below)

		tolLabel = Label(text="Ignore bulges up to")
		self.tolerance = NSTextField.textFieldWithString_(str(pref("tolerance", 1.0)))
		self.tolerance.setTranslatesAutoresizingMaskIntoConstraints_(False)
		unitLabel = Label(text="units")
		w.add(tolLabel)
		w.add(self.tolerance)
		w.add(unitLabel)
		autoLayout(self.tolerance.topAnchor(), below, 10)
		autoLayout(self.tolerance.widthAnchor(), None, 48)
		autoLayout(tolLabel.left, w.left, 16)
		autoLayout(tolLabel.top, self.tolerance.topAnchor(), 3)
		autoLayout(self.tolerance.leadingAnchor(), tolLabel.right, 6)
		autoLayout(unitLabel.left, self.tolerance.trailingAnchor(), 6)
		autoLayout(unitLabel.top, self.tolerance.topAnchor(), 3)

		self.status = Label(text="", wrapps=True, sizeStyle=NSControlSizeSmall)
		w.add(self.status)
		autoLayout(self.status.top, self.tolerance.bottomAnchor(), 12)
		autoLayout(self.status.left, w.left, 16)
		autoLayout(self.status.right, w.right, -16)

		self.button = Button("Update", callback=self.update)
		self.button.setKeyEquivalent_("\r")
		w.add(self.button)
		autoLayout(self.button.top, self.status.bottom, 12)
		autoLayout(self.button.right, w.right, -16)
		autoLayout(self.button.bottom, w.bottom, -14)

		w.open()
		focusFont(Glyphs.font)

	def settings(self):
		s = dict((key, bool(box.state())) for key, box in self.boxes.items())
		try:
			s["tolerance"] = max(0.0, float(self.tolerance.stringValue().replace(",", ".")))
		except ValueError:
			s["tolerance"] = 1.0
		for key, value in s.items():
			Glyphs.defaults[PREFIX + key] = value
		return s

	def resultTab(self, font):
		"""The tab from the previous run if still open, else any open tab this script filled."""
		tabs = list(font.tabs)
		if self.tab is not None and self.tab in tabs:
			return self.tab
		for tab in tabs:
			if isResultTab(tab):
				return tab
		return None

	def update(self, sender):
		font = Glyphs.font
		if font is None:
			self.status.setStringValue_("No font open.")
			return
		s = self.settings()
		if not (s["vertical"] or s["horizontal"]):
			self.status.setStringValue_("Tick vertical and/or horizontal.")
			return
		start = time.time()
		vGlyphs, hGlyphs, vLayers, hLayers, log = scanFont(font, s)
		layers = tabLayers(font, [(LABEL_V, vLayers), (LABEL_H, hLayers)], LABEL_NONE)

		tab = self.resultTab(font) if s["reuse"] else None
		self.tab = showInTab(font, tab, layers)
		focusFont(font)

		Glyphs.clearLog()
		print("Find Missing Extremes %s — %s (tolerance %g)" % (VERSION, font.familyName, s["tolerance"]))
		print("\n".join(log) if log else "No missing extremes.")
		self.status.setStringValue_("v" + VERSION + " · %s: %d vertical, %d horizontal glyphs (%.1f s)" % (
			time.strftime("%H:%M:%S"), len(vGlyphs), len(hGlyphs), time.time() - start))


# a panel left open by a previous run: just refresh it, otherwise open a new one
previous = getattr(builtins, "_klimFindMissingExtremes", None)
if previous is not None and previous.window.isVisible() and getattr(previous, "version", None) == VERSION:
	previous.window.orderFront_(None)
	previous.update(None)
else:
	# a panel from an older version of this script runs old code: replace it
	if previous is not None:
		try:
			previous.window.close()
		except Exception:
			pass
	builtins._klimFindMissingExtremes = FindMissingExtremes()
