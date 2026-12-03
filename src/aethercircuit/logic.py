"""Immutable MSB-first four-state vectors. Bit index zero is the LSB."""
from dataclasses import dataclass
from typing import Iterable,Sequence
import re

ALPHABET = frozenset("01XZ")

def integer(value: object, low: int, high: int, name: str="integer") -> int:
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name}: expected integer in [{low}, {high}]")
    return value

@dataclass(frozen=True, slots=True)
class Bits:
    text: str

    def __post_init__(self) -> None:
        if not isinstance(self.text, str) or not 1 <= len(self.text) <= 4096 or set(self.text) - ALPHABET:
            raise ValueError("invalid four-state vector")

    @property
    def width(self) -> int:
        return len(self.text)

    @property
    def known(self) -> bool:
        return not set(self.text) - {"0", "1"}

    @property
    def number(self) -> int | None:
        return int(self.text, 2) if self.known else None

    @classmethod
    def fill(cls, width: int, bit: str="X") -> 'Bits':
        integer(width, 1, 4096, "width")
        if bit not in ALPHABET:
            raise ValueError("invalid bit")
        return cls(bit * width)

    @classmethod
    def unsigned(cls, width: int, value: int) -> 'Bits':
        integer(width, 1, 4096, "width")
        integer(value, 0, (1 << width) - 1, "unsigned literal")
        return cls(format(value, f"0{width}b"))

    @classmethod
    def parse(cls, width: int, literal: object) -> 'Bits':
        integer(width, 1, 4096, "width")
        if type(literal) is not str:
            raise ValueError("literal must be a string")
        if re.fullmatch(r"[01XZ]+", literal) and len(literal) == width:
            return cls(literal)
        if re.fullmatch(r"0x[0-9a-fA-F]+", literal):
            return cls.unsigned(width, int(literal[2:], 16))
        if re.fullmatch(r"0d[0-9]+", literal):
            return cls.unsigned(width, int(literal[2:]))
        if re.fullmatch(r"0b[01XZ]+", literal) and len(literal) - 2 == width:
            return cls(literal[2:])
        raise ValueError("literal must have exact binary width or explicit 0x/0d prefix")

    def normalized(self) -> 'Bits':
        return Bits(self.text.replace("Z", "X"))

    def slice(self, hi: int, lo: int) -> 'Bits':
        integer(lo, 0, self.width - 1, "lo")
        integer(hi, lo, self.width - 1, "hi")
        return Bits(self.text[self.width-1-hi:self.width-lo])

    def resize(self, width: int, mode: str) -> 'Bits':
        integer(width, 1, 4096, "width")
        if mode == "truncate" and width <= self.width:
            return Bits(self.text[-width:])
        if width >= self.width and mode in ("zero", "sign"):
            return Bits(("0" if mode == "zero" else self.text[0]) * (width-self.width) + self.text)
        raise ValueError("invalid explicit resize")

def concat(*values: Bits) -> Bits:
    return Bits("".join(v.text for v in values))

def same_width(values: Sequence[Bits]) -> int:
    if not values or len({v.width for v in values}) != 1:
        raise ValueError("width mismatch")
    return values[0].width

def resolve(width: int, drivers: Iterable[Bits]) -> Bits:
    resolved_drivers = tuple(drivers)
    if not resolved_drivers:
        return Bits.fill(width, "Z")
    if same_width(resolved_drivers) != width:
        raise ValueError("driver width mismatch")
    result = []
    for column in zip(*(v.text for v in resolved_drivers)):
        active = set(column) - {"Z"}
        result.append(next(iter(active)) if len(active) == 1 else ("Z" if not active else "X"))
    return Bits("".join(result))

def merge(a: Bits, b: Bits) -> Bits:
    same_width((a,b))
    return Bits("".join(x if x == y else "X" for x,y in zip(a.text,b.text)))

def gate(kind: str, *values: Bits) -> Bits:
    same_width(values)
    if kind in ("not","buf","wire"):
        if len(values) != 1:
            raise ValueError("unary gate arity")
        return values[0] if kind == "wire" else (values[0].normalized() if kind == "buf" else Bits(values[0].text.translate(str.maketrans("01Z","10X"))))
    negated = kind in ("nand","nor","xnor")
    op = {"nand":"and","nor":"or","xnor":"xor"}.get(kind,kind)
    if op not in ("and","or","xor") or len(values) < 2:
        raise ValueError("invalid gate")
    out = []
    for col in zip(*(v.text for v in values)):
        if op == "and":
            b = "0" if "0" in col else ("1" if all(x=="1" for x in col) else "X")
        elif op == "or":
            b = "1" if "1" in col else ("0" if all(x=="0" for x in col) else "X")
        else:
            b = str(col.count("1") % 2) if all(x in "01" for x in col) else "X"
        out.append(b)
    v = Bits("".join(out))
    return gate("not",v) if negated else v

def mux(a: Bits,b: Bits,select: Bits) -> Bits:
    same_width((a,b))
    if select.width != 1:
        raise ValueError("select width")
    return a if select.text=="0" else b if select.text=="1" else merge(a,b)

def tri(data: Bits, enable: Bits) -> Bits:
    return mux(Bits.fill(data.width,"Z"),data,enable)

def arithmetic(a: Bits,b: Bits,carry: Bits,subtract: bool=False) -> tuple[Bits,Bits,Bits]:
    w = same_width((a,b))
    if carry.width != 1:
        raise ValueError("carry width")
    if not all(v.known for v in (a,b,carry)):
        return Bits.fill(w), Bits("X"), Bits("X")
    x,y,c = a.number,b.number,carry.number
    assert x is not None and y is not None and c is not None
    raw = x-y-c if subtract else x+y+c
    result = Bits.unsigned(w,raw % (1<<w))
    flag = Bits(str(int(raw < 0 if subtract else raw >= 1<<w)))
    # Exact signed range of the mathematical sum/difference, including carry.
    def signed(n: int) -> int:return n-(1<<w) if n & (1<<(w-1)) else n
    s = signed(x)-signed(y)-c if subtract else signed(x)+signed(y)+c
    overflow = Bits(str(int(not -(1<<(w-1)) <= s < (1<<(w-1)))))
    return result,flag,overflow

def zero_flag(v: Bits) -> Bits:
    return Bits("0" if "1" in v.text else "1" if v.known else "X")

def possible_edge(old: Bits,new: Bits,rising: bool=True) -> str:
    if old == new:
        return "0"
    before,after = ("0","1") if rising else ("1","0")
    if old.text == before and new.text == after:
        return "1"
    if old.text in (before,"X","Z") and new.text in (after,"X","Z"):
        return "X"
    return "0"
