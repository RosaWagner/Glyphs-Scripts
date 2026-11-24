# MenuTitle: Find Uneven Handles
# -*- coding: utf-8 -*-
from __future__ import division, print_function, unicode_literals
__doc__ = """
Finds curves with obviously uneven handles, the ones CurveEQ Balance would even out,
and shows the glyphs in a tab:
- line "uneven:": one handle is much longer than the other, relative to the triangle
  the handles form (tension ratio above the threshold, or one handle retracted)
- line "near inflection:": a handle reaches (almost) to the point where the two handle
  lines cross, so the curve is close to getting an inflection
- line "missing inflection:": the curve has an inflection point inside it (curvature
  changes direction) without a node there; the position is logged
All three tend to make bumps when converted to TrueType curves.
Uneven / near inflection only check curves CurveEQ Balance can work on: both handles on
the same side of the curve and handle directions at least 45° apart (S-curves are skipped
there; they are what the inflection check finds).
Nearly straight curves (turning less than the minimum angle, default 10°) are skipped:
on them the tensions swing wildly with 1-unit handle moves, so they can't be balanced.
A floating panel stays open: fix glyphs, press Update, and the same tab is refreshed
so fixed glyphs drop out. With "Select flagged handles" on, the handles of the flagged
curves are selected in every layer, so CurveEQ Balance can be run right away.
Checks master and brace/bracket layers (paths only, components are skipped); each glyph
is shown in the master (or brace/bracket layer) where the uneven handles are.
Details (layer, curve, tensions) go to the Macro window, which stays closed.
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

VERSION = "0.9.0"  # major.minor.patch — bump with every change: patch = fix, minor = new option / behaviour
PREFIX = "com.klim.FindUnevenHandles."
KIND_UNEVEN = "uneven"
KIND_CLOSE = "near inflection"
KIND_POINT = "missing inflection"
# (kind, tab label), in tab order
KINDS = [
	(KIND_UNEVEN, "uneven: "),
	(KIND_CLOSE, "near inflection: "),
	(KIND_POINT, "missing inflection: "),
]
LABEL_NONE = "no uneven handles"
T_EPS = 1e-3  # ignore inflections at the very ends of a curve
MIN_ANGLE = math.radians(45)  # same condition as CurveEQ Balance


# ---------- geometry ----------

def tensions(p0, p1, p2, p3, minTurn=0.0):
	"""Handle lengths as a fraction of the way to the handle-line intersection.
	Returns (t0, t3) or None when CurveEQ Balance would not touch the curve."""
	h0 = (p1[0] - p0[0], p1[1] - p0[1])
	h3 = (p2[0] - p3[0], p2[1] - p3[1])
	len0 = math.hypot(*h0)
	len3 = math.hypot(*h3)
	if len0 == 0 and len3 == 0:
		return None
	# a retracted handle takes the direction towards the other handle (as CurveEQ does)
	d0 = h0 if len0 else (p2[0] - p0[0], p2[1] - p0[1])
	d3 = h3 if len3 else (p1[0] - p3[0], p1[1] - p3[1])

	# handle directions must be at least 45° apart
	angle = abs(math.atan2(d0[1], d0[0]) - math.atan2(d3[1], d3[0]))
	angle = min(angle, 2 * math.pi - angle)
	if angle < MIN_ANGLE:
		return None

	# how much the curve turns: angle between start and end tangent (180° - handle angle)
	if math.pi - angle < minTurn:
		return None

	# both handles on the same side of the chord p0-p3 (S-curves are skipped)
	chord = (p3[0] - p0[0], p3[1] - p0[1])
	side0 = chord[0] * (p1[1] - p0[1]) - chord[1] * (p1[0] - p0[0])
	side3 = chord[0] * (p2[1] - p0[1]) - chord[1] * (p2[0] - p0[0])
	if len0 and len3 and side0 * side3 <= 0:
		return None

	# intersection p0 + s*d0 = p3 + u*d3
	cross = d0[0] * d3[1] - d0[1] * d3[0]
	if abs(cross) < 1e-9:
		return None
	s = ((p3[0] - p0[0]) * d3[1] - (p3[1] - p0[1]) * d3[0]) / cross
	u = ((p3[0] - p0[0]) * d0[1] - (p3[1] - p0[1]) * d0[0]) / cross
	if s <= 0 or u <= 0:
		return None
	side0Length = s * math.hypot(*d0)
	side3Length = u * math.hypot(*d3)
	return len0 / side0Length, len3 / side3Length


def judge(t0, t3, ratioLimit, tensionLimit):
	"""(uneven?, close to an inflection?, ratio)"""
	low, high = min(t0, t3), max(t0, t3)
	if low == 0:
		# retracted handle: the other handle defines the crossing (tension 1 by definition)
		return True, False, float("inf")
	ratio = high / low
	return ratio >= ratioLimit, high >= tensionLimit, ratio


def inflectionTs(p0, p1, p2, p3):
	"""t values strictly inside the curve where its curvature changes sign."""
	A = (p1[0] - p0[0], p1[1] - p0[1])
	B = (p2[0] - 2 * p1[0] + p0[0], p2[1] - 2 * p1[1] + p0[1])
	C = (p3[0] - 3 * p2[0] + 3 * p1[0] - p0[0], p3[1] - 3 * p2[1] + 3 * p1[1] - p0[1])
	cross = lambda u, v: u[0] * v[1] - u[1] * v[0]
	# cross(B'(t), B''(t)) / 6 = a + b t + c t²
	a, b, c = cross(A, B), cross(A, C), cross(B, C)
	scale = max(abs(a), abs(b), abs(c))
	if scale < 1e-9:
		return []  # straight line drawn as a curve
	a, b, c = a / scale, b / scale, c / scale
	if abs(c) < 1e-12:
		ts = [-a / b] if abs(b) > 1e-12 else []
	else:
		disc = b * b - 4 * a * c
		if disc <= 1e-12:
			return []  # no real root, or a double root: curvature touches 0 but keeps its sign
		r = math.sqrt(disc)
		ts = [(-b + r) / (2 * c), (-b - r) / (2 * c)]
	return sorted(t for t in ts if T_EPS < t < 1 - T_EPS)


def cubicPoint(p0, p1, p2, p3, t):
	mt = 1 - t
	return tuple(mt ** 3 * a + 3 * mt * mt * t * b + 3 * mt * t * t * c + t ** 3 * d
		for a, b, c, d in zip(p0, p1, p2, p3))


def layerProblems(layer, s):
	"""[(kinds, offcurve nodes, description)] for one layer."""
	problems = []
	for path in layer.paths:
		nodes = list(path.nodes)
		for i, node in enumerate(nodes):
			if node.type != GSCURVE:
				continue
			if not path.closed and i < 3:
				continue
			p0n, p1n, p2n = nodes[i - 3], nodes[i - 2], nodes[i - 1]
			if p1n.type != GSOFFCURVE or p2n.type != GSOFFCURVE:
				continue
			pts = [(n.position.x, n.position.y) for n in (p0n, p1n, p2n, node)]
			kinds, details = [], []

			if s["inflectionPoint"]:
				ts = inflectionTs(*pts)
				if ts:
					kinds.append(KIND_POINT)
					details.append("inflection at " + ", ".join(
						"(%d, %d)" % tuple(round(v) for v in cubicPoint(*(pts + [t]))) for t in ts))

			if s["uneven"] or s["inflection"]:
				minTurn = s["minTurn"] if s["useMinTurn"] else 0.0
				t = tensions(*(pts + [math.radians(minTurn)]))
				if t is not None:
					uneven, close, ratio = judge(t[0], t[1], s["ratio"], s["tension"])
					uneven = uneven and s["uneven"]
					close = close and s["inflection"]
					if uneven:
						kinds.append(KIND_UNEVEN)
					if close:
						kinds.append(KIND_CLOSE)
					if uneven or close:
						details.append("tensions %.2f / %.2f, ratio %s" % (
							t[0], t[1], "∞ (retracted handle)" if ratio == float("inf") else "%.2f" % ratio))

			if kinds:
				desc = "(%d, %d)→(%d, %d) %s" % (
					round(pts[0][0]), round(pts[0][1]), round(pts[3][0]), round(pts[3][1]), "; ".join(details))
				problems.append((kinds, (p1n, p2n), desc))
	return problems


def scanFont(font, s):
	"""{kind: [layers]}, {kind: set(glyph names)}, log lines, [(layer, handles)]"""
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
			problems = layerProblems(layer, s)
			if not problems:
				continue
			handles = []
			kindsHere = set()
			for kinds, offcurves, desc in problems:
				log.append("%-20s %-24s %-30s %s" % (glyph.name, layer.name, " + ".join(kinds), desc))
				handles.extend(offcurves)
				kindsHere.update(kinds)
			selections.append((layer, handles))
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


class FindUnevenHandles(object):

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
		w = Panel(title="Find Uneven Handles %s" % VERSION, frame=NSMakeRect(200, 200, 420, 300))
		w.setHidesOnDeactivate_(False)
		w.setFloatingPanel_(True)
		# only take keyboard focus when a text field is clicked, not for checkboxes / buttons
		w.setBecomesKeyOnlyIfNeeded_(True)
		self.window = w
		self.boxes = {}
		self.fields = {}
		autoLayout(w.contentView().widthAnchor(), None, 420, relation=NSLayoutRelationGreaterThanOrEqual)

		# --- what to look for ---
		title = self.header("Look for", w.top, 14)
		box = self.checkbox("Uneven handles:", "uneven", True, title.bottom, gap=8)
		self.inlineField(box, "one", "ratio", 2.0, "× longer than the other")
		box.setToolTip_("Handle lengths compared relative to the triangle the two handles form (tension). Retracted handles are always flagged.")
		box = self.checkbox("Near inflection:", "inflection", True, box.bottomAnchor(), gap=10)
		self.inlineField(box, "a handle reaches", "tension", 0.9, "of the way")
		box.setToolTip_("A handle reaches at least this fraction of the way to where the two handle lines cross (1 = all the way; beyond that the curve can get an inflection).")
		box = self.checkbox("Missing inflection points", "inflectionPoint", True, box.bottomAnchor(), gap=10)
		box.setToolTip_("The curve changes its direction of bend inside a segment, with no node there. The position is logged in the Macro window.")

		# --- script settings, separated from the checks ---
		settings = self.header("Settings", box.bottomAnchor(), 20)
		# minimum turn: only for uneven / near inflection. Not for missing inflections:
		# an S-curve's start and end tangents are often nearly parallel, so its "turn"
		# is small by nature and the filter would hide most real inflections.
		box = self.checkbox("Uneven / near inflection: ignore curves turning less than", "useMinTurn", True, settings.bottom, gap=8)
		self.inlineField(box, None, "minTurn", 10, "°")
		box.setToolTip_("Nearly straight curves can't be balanced on the unit grid: a 1-unit handle move flips the tensions. Untick for a run that ignores nothing.")
		box = self.checkbox("Selected glyphs only", "selected", False, box.bottomAnchor())
		box = self.checkbox("Select flagged handles (ready for CurveEQ Balance)", "select", True, box.bottomAnchor())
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
		s["ratio"] = number(self.fields["ratio"][0], 2.0, 1.0)
		s["tension"] = number(self.fields["tension"][0], 0.9, 0.0)
		s["minTurn"] = number(self.fields["minTurn"][0], 10, 0.0)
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
		if not (s["uneven"] or s["inflection"] or s["inflectionPoint"]):
			self.status.setStringValue_("Tick at least one thing to look for.")
			return
		start = time.time()
		layersByKind, glyphsByKind, log, selections = scanFont(font, s)

		if s["select"]:
			for layer, handles in selections:
				layer.selection = handles

		layers = tabLayers(font, [(label, layersByKind[kind]) for kind, label in KINDS], LABEL_NONE)
		tab = self.resultTab(font) if s["reuse"] else None
		self.tab = showInTab(font, tab, layers)
		focusFont(font)

		Glyphs.clearLog()
		print("Find Uneven Handles %s — %s (ratio ≥ %g, tension ≥ %g, %s)" % (
			VERSION, font.familyName, s["ratio"], s["tension"],
			"curves turning ≥ %g°" % s["minTurn"] if s["useMinTurn"] else "nearly straight curves included"))
		print("\n".join(log) if log else "No uneven handles.")
		counts = ", ".join("%d %s" % (len(glyphsByKind[kind]), kind) for kind, _ in KINDS)
		self.status.setStringValue_("v" + VERSION + " · %s: %s (glyphs, %.1f s)" % (time.strftime("%H:%M:%S"), counts, time.time() - start))


# a panel left open by a previous run: just refresh it, otherwise open a new one
previous = getattr(builtins, "_klimFindUnevenHandles", None)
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
	builtins._klimFindUnevenHandles = FindUnevenHandles()
