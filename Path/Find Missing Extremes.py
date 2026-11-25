# MenuTitle: Find Missing Extremes
# -*- coding: utf-8 -*-
from __future__ import division, print_function, unicode_literals
__doc__ = """
Finds curves that run past an extremum without a node on it and shows the glyphs in a tab:
- line "vertical:": missing node on a vertical tangent (x extreme, handles above and below)
- line "horizontal:": missing node on a horizontal tangent (y extreme, handles left and right)
A floating panel stays open: fix glyphs, press Update, and the same tab is refreshed
so fixed glyphs drop out (untick "Reuse tab" to get a new tab each time).
With "Select curves with missing extremes" on, the nodes of those curves are selected.
Checks master and brace/bracket layers (paths only, components are skipped), all glyphs.
Each glyph is shown in the master (or brace/bracket layer) where the extreme is missing.
Details (master, position, bulge) go to the Macro window, which stays closed.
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

VERSION = "0.5.1"  # major.minor.patch — bump with every change: patch = fix, minor = new option / behaviour
PREFIX = "com.klim.FindMissingExtremes."
KIND_V = "vertical"
KIND_H = "horizontal"
# (kind, tab label), in tab order; the kind is also the checkbox pref key
KINDS = [
	(KIND_V, "vertical: "),
	(KIND_H, "horizontal: "),
]
LABEL_NONE = "no missing extremes"
T_EPS = 1e-6
MIN_BULGE = 0.01  # with "Ignore small bulges" off: anything beyond floating point noise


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


def layerProblems(layer, s, slant):
	"""[(kind, x, y, bulge, segment nodes)] for one layer."""
	tolerance = s["tolerance"] if s["ignoreSmallBulges"] else MIN_BULGE
	problems = []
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
			if s[KIND_V]:
				# italic option: measure along the italic angle (de-slanted x)
				axis = [x - y * slant for x, y in zip(xs, ys)] if slant else xs
				for t, bulge in missingOnAxis(axis, tolerance):
					problems.append((KIND_V, cubic(*(xs + [t])), cubic(*(ys + [t])), bulge, segment))
			if s[KIND_H]:
				for t, bulge in missingOnAxis(ys, tolerance):
					problems.append((KIND_H, cubic(*(xs + [t])), cubic(*(ys + [t])), bulge, segment))
	return problems


def scanFont(font, s):
	"""{kind: [layers]}, {kind: set(glyph names)}, log lines, [(layer, nodes)]"""
	if s["selected"]:
		glyphs = []
		for layer in font.selectedLayers or []:
			if layer and layer.parent and layer.parent not in glyphs:
				glyphs.append(layer.parent)
	else:
		glyphs = list(font.glyphs)
	layersByKind = dict((k, []) for k, _ in KINDS)
	glyphsByKind = dict((k, set()) for k, _ in KINDS)
	log, selections = [], []
	for glyph in glyphs:
		for layer in glyph.layers:
			if not (layer.isMasterLayer or layer.isSpecialLayer) or not layer.paths:
				continue
			slant = 0
			if s["italic"]:
				master = layer.associatedFontMaster()
				if master and master.italicAngle:
					slant = math.tan(math.radians(master.italicAngle))
			problems = layerProblems(layer, s, slant)
			if not problems:
				continue
			nodes, kindsHere = [], set()
			for kind, x, y, bulge, segment in problems:
				log.append("%-20s %-24s %-10s at (%d, %d), bulge %.1f" % (glyph.name, layer.name, kind, round(x), round(y), bulge))
				kindsHere.add(kind)
				nodes.extend(n for n in segment if n not in nodes)
			selections.append((layer, nodes))
			for kind, _ in KINDS:
				if kind in kindsHere:
					layersByKind[kind].append(layer)
					glyphsByKind[kind].add(glyph.name)
	return layersByKind, glyphsByKind, log, selections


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
	return any(text.startswith(label.strip()) for _, label in KINDS) or text.startswith(LABEL_NONE)


# ---------- panel ----------

def pref(key, default):
	value = Glyphs.defaults[PREFIX + key]
	return default if value is None else value


def number(field, default, minimum):
	try:
		return max(minimum, float(field.stringValue().replace(",", ".")))
	except ValueError:
		return default



class FindMissingExtremes(object):

	def __init__(self):
		self.version = VERSION
		self.tab = None
		self.build()
		self.update(None)

	# ---------- layout helpers: every row is pinned top-down, nothing stretches ----------

	def hug(self, view):
		"""Keep a control at its natural height (otherwise Auto Layout may stretch it)."""
		view.setContentHuggingPriority_forOrientation_(1000, 1)
		view.setContentCompressionResistancePriority_forOrientation_(1000, 1)

	def checkbox(self, title, key, default, above, gap=6, indent=16):
		box = NSButton.checkboxWithTitle_target_action_(title, None, None)
		box.setTranslatesAutoresizingMaskIntoConstraints_(False)
		box.setState_(1 if pref(key, default) else 0)
		self.hug(box)
		self.window.add(box)
		autoLayout(box.topAnchor(), above, gap)
		autoLayout(box.leadingAnchor(), self.window.left, indent)
		self.boxes[key] = box
		return box

	def inlineField(self, anchorView, before, key, default, after):
		"""'before [field] after' on the same row, right of anchorView."""
		w = self.window
		field = NSTextField.textFieldWithString_("%g" % pref(key, default))
		field.setTranslatesAutoresizingMaskIntoConstraints_(False)
		self.hug(field)
		w.add(field)
		autoLayout(field.widthAnchor(), None, 44)
		autoLayout(field.centerYAnchor(), anchorView.centerYAnchor(), 0)
		left = anchorView.trailingAnchor()
		if before:
			label = Label(text=before)
			w.add(label)
			autoLayout(label.left, left, 6)
			autoLayout(label.centerYAnchor(), field.centerYAnchor(), 0)
			left = label.right
		autoLayout(field.leadingAnchor(), left, 6)
		if after:
			unit = Label(text=after)
			w.add(unit)
			autoLayout(unit.left, field.trailingAnchor(), 6)
			autoLayout(unit.centerYAnchor(), field.centerYAnchor(), 0)
		self.fields[key] = (field, default)
		return field

	def header(self, text, above, gap):
		label = Label(text=text)
		label.setFont_(NSFont.boldSystemFontOfSize_(12))
		self.window.add(label)
		autoLayout(label.top, above, gap)
		autoLayout(label.left, self.window.left, 16)
		return label

	def build(self):
		w = Panel(title="Find Missing Extremes %s" % VERSION, frame=NSMakeRect(200, 200, 400, 300))
		w.setHidesOnDeactivate_(False)
		w.setFloatingPanel_(True)
		# only take keyboard focus when a text field is clicked, not for checkboxes / buttons
		w.setBecomesKeyOnlyIfNeeded_(True)
		self.window = w
		self.boxes = {}
		self.fields = {}
		autoLayout(w.contentView().widthAnchor(), None, 380, relation=NSLayoutRelationGreaterThanOrEqual)

		# --- what to look for ---
		title = self.header("Look for missing extremes on", w.top, 14)
		box = self.checkbox("Vertical stems (x extreme, handles above / below)", KIND_V, True, title.bottom, gap=8)
		box.setToolTip_("The curve has a vertical tangent without a node on it.")
		box = self.checkbox("Horizontal stems (y extreme, handles left / right)", KIND_H, True, box.bottomAnchor())
		box.setToolTip_("The curve has a horizontal tangent without a node on it.")

		# --- script settings, separated from the checks ---
		settings = self.header("Settings", box.bottomAnchor(), 20)
		# pref key renamed in 0.5.1 so the new default (off) applies even where 0.5.0 saved "on"
		box = self.checkbox("Ignore bulges up to", "ignoreSmallBulges", False, settings.bottom, gap=8)
		self.inlineField(box, None, "tolerance", 1.0, "units past the end nodes")
		box.setToolTip_("Skip curves that pass their end nodes by only this much (invisible). Untick for a run that ignores nothing.")
		box = self.checkbox("Italic masters: vertical extremes along the italic angle", "italic", False, box.bottomAnchor())
		box.setToolTip_("In masters with an italic angle, look for extremes perpendicular to the slant instead of true vertical tangents.")
		box = self.checkbox("Selected glyphs only", "selected", False, box.bottomAnchor())
		box = self.checkbox("Select curves with missing extremes", "select", True, box.bottomAnchor())
		box = self.checkbox("Reuse tab (refresh the result tab)", "reuse", True, box.bottomAnchor())

		self.status = Label(text="", wrapps=True, sizeStyle=NSControlSizeSmall)
		w.add(self.status)
		autoLayout(self.status.top, box.bottomAnchor(), 16)
		autoLayout(self.status.left, w.left, 16)
		autoLayout(self.status.right, w.right, -16)

		self.button = Button("Update", callback=self.update)
		self.button.setKeyEquivalent_("\r")
		w.add(self.button)
		autoLayout(self.button.top, self.status.bottom, 12)
		autoLayout(self.button.right, w.right, -16)
		autoLayout(self.button.bottom, w.bottom, -14)

		# size the panel to its content, so no row gets stretched to fill a too-tall window
		w.contentView().layoutSubtreeIfNeeded()
		w.setContentSize_(w.contentView().fittingSize())
		w.open()
		focusFont(Glyphs.font)

	def settings(self):
		s = dict((key, bool(box.state())) for key, box in self.boxes.items())
		s["tolerance"] = number(self.fields["tolerance"][0], 1.0, 0.0)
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
		if not any(s[kind] for kind, _ in KINDS):
			self.status.setStringValue_("Tick vertical and/or horizontal.")
			return
		start = time.time()
		layersByKind, glyphsByKind, log, selections = scanFont(font, s)

		if s["select"]:
			for layer, nodes in selections:
				layer.selection = nodes

		layers = tabLayers(font, [(label, layersByKind[kind]) for kind, label in KINDS], LABEL_NONE)
		tab = self.resultTab(font) if s["reuse"] else None
		self.tab = showInTab(font, tab, layers)
		focusFont(font)

		Glyphs.clearLog()
		print("Find Missing Extremes %s — %s (%s%s)" % (VERSION, font.familyName,
			"bulges ≤ %g units ignored" % s["tolerance"] if s["ignoreSmallBulges"] else "small bulges included",
			", italic angle" if s["italic"] else ""))
		print("\n".join(log) if log else "No missing extremes.")
		counts = ", ".join("%d %s" % (len(glyphsByKind[kind]), kind) for kind, _ in KINDS)
		self.status.setStringValue_("v" + VERSION + " · %s: %s (glyphs, %.1f s)" % (time.strftime("%H:%M:%S"), counts, time.time() - start))


# a panel left open by the same version: just refresh it; an older version is replaced
previous = getattr(builtins, "_klimFindMissingExtremes", None)
if previous is not None and previous.window.isVisible() and getattr(previous, "version", None) == VERSION:
	previous.window.orderFront_(None)
	previous.update(None)
else:
	if previous is not None:
		try:
			previous.window.close()
		except Exception:
			pass
	builtins._klimFindMissingExtremes = FindMissingExtremes()
