# MenuTitle: Find Overlaying Segments
# -*- coding: utf-8 -*-
from __future__ import division, print_function, unicode_literals
__doc__ = """
Finds segments that lie exactly on top of each other (overlay, not just cross) and shows
the glyphs in a tab:
- line "paths:": contours of the layer overlay each other or themselves (shared edge,
  duplicated path, a contour running back over itself)
- line "components:": a contour, or another component, lies exactly on a component's edge
  (overlays inside one component are reported in that component's own glyph)
Lines and curves both count, in either direction, also when only part of a segment is
shared. Crossings, corners and curves that only touch are not reported.
A floating panel stays open: fix glyphs, press Update, and the same tab is refreshed so
fixed glyphs drop out. With "Select overlaying segments" on, the nodes of the overlaying
segments are selected (own paths only; component outlines can't be selected).
Checks master and brace/bracket layers; each glyph is shown in the master (or brace/bracket
layer) where the overlay is. Details (segments, shared stretch, length) go to the Macro
window, which stays closed.
"""

import math
import time
import builtins
from GlyphsApp import Glyphs, GSControlLayer
from GlyphsApp.UI import Panel, Label, Button, autoLayout
from AppKit import NSButton, NSTextField, NSMakeRect, NSFont, NSControlSizeSmall, NSLayoutRelationGreaterThanOrEqual

try:
	from GlyphsApp import GSLINE, GSCURVE, GSOFFCURVE
except ImportError:
	GSLINE, GSCURVE, GSOFFCURVE = "line", "curve", "offcurve"

VERSION = "0.3.0"  # major.minor.patch — bump with every change: patch = fix, minor = new option / behaviour
PREFIX = "com.klim.FindOverlayingSegments."
KIND_PATHS = "paths"
KIND_COMPONENT = "components"
# (kind, tab label), in tab order; the kind is also the checkbox pref key
KINDS = [
	(KIND_PATHS, "paths: "),
	(KIND_COMPONENT, "components: "),
]
LABEL_NONE = "no overlaying segments"

# Exact overlays only: EPS just absorbs floating point and the flattening of curves
# (no setting, Rosalie: "we look for exactly overlaying").
EPS = 0.05
STEP_A = 0.5       # sampling step along the tested segment, units
STEP_B = 0.5       # flattening step of the other segment (chord error < 0.01 for radii > 3)
MIN_LENGTH = 1.0   # shorter shared stretches are crossings or corners, not overlays
COARSE = 24        # samples per segment for the quick point-on-segment test
ANGLE_EPS = 0.01   # radians: directions this close count as the same
STAY_RATIO = 0.75  # an overlay stays on the other segment: its stretch at EPS/4 is at least this share of the stretch at EPS


# ---------- geometry ----------

def cubicPoint(p0, p1, p2, p3, t):
	mt = 1 - t
	return (mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t ** 3 * p3[0],
		mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t ** 3 * p3[1])


def flatten(seg, step):
	"""Points along a segment (2 points = line, 4 = cubic), about `step` units apart."""
	if len(seg) == 2:
		(x0, y0), (x1, y1) = seg
		n = max(1, int(math.ceil(math.hypot(x1 - x0, y1 - y0) / step)))
		return [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n) for i in range(n + 1)]
	approx = sum(math.hypot(seg[k + 1][0] - seg[k][0], seg[k + 1][1] - seg[k][1]) for k in range(3))
	n = max(2, min(8000, int(math.ceil(approx / step))))
	return [cubicPoint(seg[0], seg[1], seg[2], seg[3], i / n) for i in range(n + 1)]


def bounds(pts, pad=0.0):
	xs = [p[0] for p in pts]
	ys = [p[1] for p in pts]
	return (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)


def boundsTouch(a, b):
	return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


class Polyline(object):
	"""A flattened segment with a grid index for fast point distance queries."""
	CELL = 4.0

	def __init__(self, pts):
		self.pts = pts
		self.box = bounds(pts)
		self.grid = {}
		for k in range(len(pts) - 1):
			(x0, y0), (x1, y1) = pts[k], pts[k + 1]
			for cx in range(int(math.floor(min(x0, x1) / self.CELL)), int(math.floor(max(x0, x1) / self.CELL)) + 1):
				for cy in range(int(math.floor(min(y0, y1) / self.CELL)), int(math.floor(max(y0, y1) / self.CELL)) + 1):
					self.grid.setdefault((cx, cy), []).append(k)

	def near(self, p, limit):
		"""True if p is within limit of the polyline."""
		x, y = p
		box = self.box
		if x < box[0] - limit or x > box[2] + limit or y < box[1] - limit or y > box[3] + limit:
			return False
		r = int(math.ceil(limit / self.CELL))
		cx0, cy0 = int(math.floor(x / self.CELL)), int(math.floor(y / self.CELL))
		for cx in range(cx0 - r, cx0 + r + 1):
			for cy in range(cy0 - r, cy0 + r + 1):
				for k in self.grid.get((cx, cy), ()):
					(x0, y0), (x1, y1) = self.pts[k], self.pts[k + 1]
					dx, dy = x1 - x0, y1 - y0
					l2 = dx * dx + dy * dy
					t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / l2))
					if math.hypot(x - x0 - t * dx, y - y0 - t * dy) <= limit:
						return True
		return False


def longestRun(samples, other, tol):
	"""Longest stretch of consecutive samples within tol of `other`: (length, start, end)."""
	best = (0.0, None, None)
	length, start = 0.0, None
	for k, p in enumerate(samples):
		if other.near(p, tol):
			if start is None:
				start, length = k, 0.0
			else:
				q = samples[k - 1]
				length += math.hypot(p[0] - q[0], p[1] - q[1])
			if length > best[0]:
				best = (length, samples[start], p)
		else:
			start = None
	return best


def lineOverlay(a, b):
	"""Shared stretch of two straight segments, exactly collinear: (length, start, end) or None."""
	(ax0, ay0), (ax1, ay1) = a
	(bx0, by0), (bx1, by1) = b
	dx, dy = ax1 - ax0, ay1 - ay0
	length = math.hypot(dx, dy)
	if length == 0:
		return None
	for x, y in b:  # both ends of b on a's line
		if abs((x - ax0) * dy - (y - ay0) * dx) / length > EPS:
			return None
	ux, uy = dx / length, dy / length
	t0 = (bx0 - ax0) * ux + (by0 - ay0) * uy
	t1 = (bx1 - ax0) * ux + (by1 - ay0) * uy
	lo, hi = max(0.0, min(t0, t1)), min(length, max(t0, t1))
	if hi - lo < MIN_LENGTH:
		return None
	return (hi - lo, (ax0 + ux * lo, ay0 + uy * lo), (ax0 + ux * hi, ay0 + uy * hi))


def segmentLength(pts):
	if len(pts) == 2:
		return math.hypot(pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])
	flat = flatten(pts, STEP_B)
	return sum(math.hypot(flat[k + 1][0] - flat[k][0], flat[k + 1][1] - flat[k][1]) for k in range(len(flat) - 1))


def overlay(a, b, tol):
	"""Shared stretch of two segments (a: sample points, b: Polyline) as (length, start, end),
	or None. An overlay stays within tol for at least MIN_LENGTH units and mostly within
	tol/4 too: a tangent touch or a shallow crossing only passes close."""
	if not boundsTouch(bounds(a, tol), b.box):
		return None
	run = longestRun(a, b, tol)
	if run[0] < MIN_LENGTH:
		return None
	tight = longestRun(a, b, tol / 4.0)
	if tight[0] < STAY_RATIO * run[0]:
		return None
	return run


# ---------- segments ----------

def pathSegments(nodes, closed, transform=None):
	"""[(points, nodes)] for every line / cubic segment of a path."""
	segments = []
	for i, node in enumerate(nodes):
		if node.type == GSLINE:
			if i == 0 and not closed:
				continue
			ns = (nodes[i - 1], node)
		elif node.type == GSCURVE:
			if i < 3 and not closed:
				continue
			ns = (nodes[i - 3], nodes[i - 2], nodes[i - 1], node)
			if ns[1].type != GSOFFCURVE or ns[2].type != GSOFFCURVE:
				continue
		else:
			continue
		pts = [(n.position.x, n.position.y) for n in ns]
		if transform:
			a, b, c, d, tx, ty = transform
			pts = [(a * x + c * y + tx, b * x + d * y + ty) for x, y in pts]
		segments.append((pts, ns))
	return segments


def componentLayer(comp, layer):
	"""The (decomposed) layer a component draws. Cached per Update: the same base glyphs
	are used by many composites."""
	src = None
	try:
		src = comp.componentLayer
	except Exception:
		pass
	if src is None:
		glyph = comp.component
		if glyph is None:
			return None
		src = glyph.layers[layer.associatedMasterId]
	if src is None:
		return None
	key = (comp.componentName, src.layerId)
	if key not in COMPONENT_CACHE:
		dec = src.copyDecomposedLayer() if src.components else src
		COMPONENT_CACHE[key] = [([(n.position.x, n.position.y, n.type) for n in path.nodes], path.closed) for path in dec.paths]
	return COMPONENT_CACHE[key]


COMPONENT_CACHE = {}


class _N(object):
	"""Plain node stand-in for cached component outlines."""
	__slots__ = ("position", "type")

	def __init__(self, x, y, t):
		self.position = _P(x, y)
		self.type = t


class _P(object):
	__slots__ = ("x", "y")

	def __init__(self, x, y):
		self.x, self.y = x, y


class Segment(object):
	def __init__(self, pts, nodes, source, label):
		self.pts = pts
		self.nodes = nodes      # GSNodes of the own path, None for component outlines
		self.source = source    # ("path", index) or ("component", index)
		self.label = label
		self._samples = self._poly = self._coarse = None
		self.box = bounds(pts)  # control points contain the curve

	def samples(self):
		if self._samples is None:
			self._samples = flatten(self.pts, STEP_A)
		return self._samples

	def coarse(self):
		if self._coarse is None:
			self._coarse = [pointAt(self.pts, i / float(COARSE)) for i in range(COARSE + 1)]
		return self._coarse

	def poly(self):
		if self._poly is None:
			self._poly = Polyline(flatten(self.pts, STEP_B))
		return self._poly

	def describe(self):
		return "%s (%d, %d)→(%d, %d)" % (self.label, round(self.pts[0][0]), round(self.pts[0][1]),
			round(self.pts[-1][0]), round(self.pts[-1][1]))


def layerSegments(layer, withComponents):
	segments = []
	for pi, path in enumerate(layer.paths):
		for pts, ns in pathSegments(list(path.nodes), path.closed):
			segments.append(Segment(pts, ns, ("path", pi), "path %d" % (pi + 1)))
	if withComponents:
		for ci, comp in enumerate(layer.components):
			src = componentLayer(comp, layer)
			if src is None:
				continue
			transform = tuple(comp.transform)
			for nodes, closed in src:
				for pts, ns in pathSegments([_N(*n) for n in nodes], closed, transform):
					segments.append(Segment(pts, None, ("component", ci), comp.componentName))
	return segments


def same(p, q):
	return abs(p[0] - q[0]) <= EPS and abs(p[1] - q[1]) <= EPS


def derivative(pts, t):
	if len(pts) == 2:
		return (pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])
	p0, p1, p2, p3 = pts
	mt = 1 - t
	return (3 * (mt * mt * (p1[0] - p0[0]) + 2 * mt * t * (p2[0] - p1[0]) + t * t * (p3[0] - p2[0])),
		3 * (mt * mt * (p1[1] - p0[1]) + 2 * mt * t * (p2[1] - p1[1]) + t * t * (p3[1] - p2[1])))


def pointAt(pts, t):
	if len(pts) == 2:
		return (pts[0][0] + (pts[1][0] - pts[0][0]) * t, pts[0][1] + (pts[1][1] - pts[0][1]) * t)
	return cubicPoint(pts[0], pts[1], pts[2], pts[3], t)


def unit(v):
	l = math.hypot(v[0], v[1])
	return None if l < 1e-9 else (v[0] / l, v[1] / l)


def inward(pts, end):
	"""Direction from an end point (0 = start, 1 = end) into the segment (retracted handles ok)."""
	ordered = pts if end == 0 else pts[::-1]
	for q in ordered[1:]:
		d = unit((q[0] - ordered[0][0], q[1] - ordered[0][1]))
		if d:
			return d
	return None


def project(seg, p):
	"""(t, distance) of the point of segment `seg` nearest to p."""
	pts = seg.pts
	if len(pts) == 2:
		(x0, y0), (x1, y1) = pts
		dx, dy = x1 - x0, y1 - y0
		l2 = dx * dx + dy * dy
		t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((p[0] - x0) * dx + (p[1] - y0) * dy) / l2))
		return t, math.hypot(p[0] - x0 - t * dx, p[1] - y0 - t * dy)
	coarse = seg.coarse()
	k = min(range(len(coarse)), key=lambda i: (coarse[i][0] - p[0]) ** 2 + (coarse[i][1] - p[1]) ** 2)
	t = k / (len(coarse) - 1.0)
	for _ in range(8):  # Newton on the squared distance
		q = pointAt(pts, t)
		d1 = derivative(pts, t)
		h = 1e-4
		d1b = derivative(pts, min(1.0, t + h))
		d2 = ((d1b[0] - d1[0]) / h, (d1b[1] - d1[1]) / h)
		g = (q[0] - p[0]) * d1[0] + (q[1] - p[1]) * d1[1]
		gg = d1[0] * d1[0] + d1[1] * d1[1] + (q[0] - p[0]) * d2[0] + (q[1] - p[1]) * d2[1]
		if gg <= 0:
			break
		t = max(0.0, min(1.0, t - g / gg))
	q = pointAt(pts, t)
	return t, math.hypot(q[0] - p[0], q[1] - p[1])


def mayOverlay(a, b):
	"""Cheap necessary condition: a shared stretch always starts at an end point of one
	segment lying on the other, with both segments heading the same way from there.
	(A smooth node between two segments fails: they head away from each other.)"""
	for src, other in ((a, b), (b, a)):
		for end in (0, 1):
			p = src.pts[0] if end == 0 else src.pts[-1]
			ob = other.box
			if p[0] < ob[0] - EPS or p[0] > ob[2] + EPS or p[1] < ob[1] - EPS or p[1] > ob[3] + EPS:
				continue
			t, d = project(other, p)
			if d > EPS:
				continue
			into = inward(src.pts, end)
			if into is None:
				continue
			if same(p, other.pts[0]):
				ways = [inward(other.pts, 0)]
			elif same(p, other.pts[-1]):
				ways = [inward(other.pts, 1)]
			else:
				tangent = unit(derivative(other.pts, t))
				ways = [tangent, (-tangent[0], -tangent[1])] if tangent else []
			for w in ways:
				if w and abs(into[0] * w[1] - into[1] * w[0]) < ANGLE_EPS and into[0] * w[0] + into[1] * w[1] > 0:
					return True
	return False


def segmentOverlay(a, b):
	"""Shared stretch of two Segments: (length, start, end) or None."""
	if len(a.pts) == len(b.pts):
		if all(same(p, q) for p, q in zip(a.pts, b.pts)) or all(same(p, q) for p, q in zip(a.pts, b.pts[::-1])):
			return (segmentLength(a.pts), a.pts[0], a.pts[-1])  # identical segment
		if len(a.pts) == 2:
			return lineOverlay(a.pts, b.pts)
	if not mayOverlay(a, b):
		return None
	return overlay(a.samples(), b.poly(), EPS)


def layerProblems(layer, s):
	"""[(kind, segment A, segment B, (length, start, end))] for one layer."""
	wanted = set(kind for kind, _ in KINDS if s[kind])
	segments = layerSegments(layer, KIND_COMPONENT in wanted)
	problems = []
	boxes = [(seg.box[0] - EPS, seg.box[1] - EPS, seg.box[2] + EPS, seg.box[3] + EPS) for seg in segments]
	for i in range(len(segments)):
		a = segments[i]
		for j in range(i + 1, len(segments)):
			b = segments[j]
			if a.source[0] == "component" and a.source == b.source:
				continue  # inside one component: reported in the component's own glyph
			kind = KIND_COMPONENT if "component" in (a.source[0], b.source[0]) else KIND_PATHS
			if kind not in wanted or not boundsTouch(boxes[i], boxes[j]):
				continue
			run = segmentOverlay(a, b)
			if run is not None:
				problems.append((kind, a, b, run))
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
			if not (layer.isMasterLayer or layer.isSpecialLayer) or not layer.shapes:
				continue
			problems = layerProblems(layer, s)
			if not problems:
				continue
			nodes, kindsHere = [], set()
			for kind, a, b, (length, start, end) in problems:
				where = "same path" if a.source == b.source else kind
				log.append("%-20s %-24s %-12s %s on %s: %d units from (%d, %d) to (%d, %d)" % (
					glyph.name, layer.name, where, a.describe(), b.describe(), round(length),
					round(start[0]), round(start[1]), round(end[0]), round(end[1])))
				kindsHere.add(kind)
				for seg in (a, b):
					if seg.nodes:
						nodes.extend(n for n in seg.nodes if n not in nodes)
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



class FindOverlayingSegments(object):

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
		w = Panel(title="Find Overlaying Segments %s" % VERSION, frame=NSMakeRect(200, 200, 400, 300))
		w.setHidesOnDeactivate_(False)
		w.setFloatingPanel_(True)
		# only take keyboard focus when a text field is clicked, not for checkboxes / buttons
		w.setBecomesKeyOnlyIfNeeded_(True)
		self.window = w
		self.boxes = {}
		self.fields = {}
		autoLayout(w.contentView().widthAnchor(), None, 380, relation=NSLayoutRelationGreaterThanOrEqual)

		# --- what to look for ---
		title = self.header("Look for overlaying segments", w.top, 14)
		box = self.checkbox("Paths", "paths", True, title.bottom, gap=8)
		box.setToolTip_("Contours of the layer lie on each other or on themselves: a shared edge, a duplicated path, a spur or doubled edge.")
		box = self.checkbox("Components", "components", True, box.bottomAnchor())
		box.setToolTip_("A contour, or another component, lies on a component's edge. Overlays inside one component are reported in that component's own glyph.")

		# --- script settings, separated from the checks ---
		settings = self.header("Settings", box.bottomAnchor(), 20)
		box = self.checkbox("Selected glyphs only", "selected", False, settings.bottom, gap=8)
		box = self.checkbox("Select overlaying segments", "select", True, box.bottomAnchor())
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
			self.status.setStringValue_("Tick at least one thing to look for.")
			return
		start = time.time()
		COMPONENT_CACHE.clear()
		layersByKind, glyphsByKind, log, selections = scanFont(font, s)
		COMPONENT_CACHE.clear()

		if s["select"]:
			for layer, nodes in selections:
				layer.selection = nodes

		layers = tabLayers(font, [(label, layersByKind[kind]) for kind, label in KINDS], LABEL_NONE)
		tab = self.resultTab(font) if s["reuse"] else None
		self.tab = showInTab(font, tab, layers)
		focusFont(font)

		Glyphs.clearLog()
		print("Find Overlaying Segments %s — %s" % (VERSION, font.familyName))
		print("\n".join(log) if log else "No overlaying segments.")
		counts = ", ".join("%d %s" % (len(glyphsByKind[kind]), kind) for kind, _ in KINDS)
		self.status.setStringValue_("v" + VERSION + " · %s: %s (glyphs, %.1f s)" % (time.strftime("%H:%M:%S"), counts, time.time() - start))


# a panel left open by the same version: just refresh it; an older version is replaced
previous = getattr(builtins, "_klimFindOverlayingSegments", None)
if previous is not None and previous.window.isVisible() and getattr(previous, "version", None) == VERSION:
	previous.window.orderFront_(None)
	previous.update(None)
else:
	if previous is not None:
		try:
			previous.window.close()
		except Exception:
			pass
	builtins._klimFindOverlayingSegments = FindOverlayingSegments()
