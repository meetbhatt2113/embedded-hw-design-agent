"""Tool-neutral design model shared by every parser, checker and generator."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Pin:
    num: str
    name: str = ""
    type: str = ""  # KiCad electrical type: input, output, power_in, passive, ...
    net: str | None = None

    @property
    def no_connect(self) -> bool:
        return "no_connect" in (self.type or "")


@dataclass
class Component:
    ref: str
    value: str = ""
    footprint: str = ""
    mpn: str = ""
    description: str = ""
    pins: dict = field(default_factory=dict)  # num -> Pin
    x: float | None = None
    y: float | None = None
    rot: float = 0.0
    layer: str = ""
    dnp: bool = False
    props: dict = field(default_factory=dict)

    def nets(self) -> set:
        return {p.net for p in self.pins.values() if p.net}


@dataclass
class Track:
    net: str
    width: float
    layer: str
    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def length(self) -> float:
        return ((self.x2 - self.x1) ** 2 + (self.y2 - self.y1) ** 2) ** 0.5


@dataclass
class Via:
    net: str
    x: float
    y: float
    size: float
    drill: float


@dataclass
class Pad:
    ref: str
    num: str
    net: str
    x: float
    y: float
    w: float
    h: float
    layers: tuple = ()
    rot: float = 0.0  # degrees, absolute (w is along the rotated x axis)
    drill: float = 0.0  # mm, 0 = SMD
    shape: str = ""     # circle / rect / oval / roundrect (for drawings)


@dataclass
class Zone:
    net: str
    layers: tuple = ()


@dataclass
class Design:
    name: str = ""
    source: str = ""
    fmt: str = ""
    components: dict = field(default_factory=dict)  # ref -> Component
    nets: dict = field(default_factory=dict)  # net -> [(ref, pin)]
    has_connectivity: bool = False
    has_layout: bool = False
    tracks: list = field(default_factory=list)
    vias: list = field(default_factory=list)
    pads: list = field(default_factory=list)
    zones: list = field(default_factory=list)
    outline: tuple | None = None  # (minx, miny, maxx, maxy) in mm
    copper_layers: int = 0
    duplicate_refs: list = field(default_factory=list)
    notes: list = field(default_factory=list)

    def comp(self, ref: str) -> Component:
        c = self.components.get(ref)
        if c is None:
            c = self.components[ref] = Component(ref)
        return c

    def connect(self, net, ref, pin, pin_name="", pin_type=""):
        c = self.comp(ref)
        p = c.pins.get(pin) or Pin(pin)
        p.name = p.name or pin_name
        p.type = p.type or pin_type
        p.net = net
        c.pins[pin] = p
        nodes = self.nets.setdefault(net, [])
        if (ref, pin) not in nodes:
            nodes.append((ref, pin))

    def net_comps(self, net) -> list:
        seen = []
        for r, _ in self.nets.get(net, []):
            if r not in seen:
                seen.append(r)
        return seen

    def comp_nets(self, ref) -> set:
        c = self.components.get(ref)
        return c.nets() if c else set()

    def summary(self) -> str:
        s = f"{len(self.components)} components, {len(self.nets)} nets"
        if self.has_layout:
            s += f", {self.copper_layers}-layer layout, {len(self.tracks)} tracks, {len(self.vias)} vias"
        return s
