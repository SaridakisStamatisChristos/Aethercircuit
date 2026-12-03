"""Immutable MSB-first four-state vectors. Bit index zero is the LSB."""
from dataclasses import dataclass
import re

ALPHABET = frozenset("01XZ")

def integer(value, low, high, name="integer"):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name}: expected integer in [{low}, {high}]")
    return value

@dataclass(frozen=True, slots=True)
class Bits:
    text: str

    def __post_init__(self):
        if not isinstance(self.text, str) or not 1 <= len(self.text) <= 4096 or set(self.text) - ALPHABET:
            raise ValueError("invalid four-state vector")

    @property
    def width(self):
        return len(self.text)

    @property
    def known(self):
        return not set(self.text) - {"0", "1"}

    @property
    def number(self):
        return int(self.text, 2) if self.known else None

    @classmethod
    def fill(cls, width, bit="X"):
        integer(width, 1, 4096, "width")
        if bit not in ALPHABET:
            raise ValueError("invalid bit")
        return cls(bit * width)

    @classmethod
    def unsigned(cls, width, value):
        integer(width, 1, 4096, "width")
        integer(value, 0, (1 << width) - 1, "unsigned literal")
        return cls(format(value, f"0{width}b"))

    @classmethod
    def parse(cls, width, literal):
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

    def normalized(self):
        return Bits(self.text.replace("Z", "X"))

    def slice(self, hi, lo):
        integer(lo, 0, self.width - 1, "lo")
        integer(hi, lo, self.width - 1, "hi")
        return Bits(self.text[self.width-1-hi:self.width-lo])

    def resize(self, width, mode):
        integer(width, 1, 4096, "width")
        if mode == "truncate" and width <= self.width:
            return Bits(self.text[-width:])
        if width >= self.width and mode in ("zero", "sign"):
            return Bits(("0" if mode == "zero" else self.text[0]) * (width-self.width) + self.text)
        raise ValueError("invalid explicit resize")

def concat(*values):
    return Bits("".join(v.text for v in values))

def same_width(values):
    if not values or len({v.width for v in values}) != 1:
        raise ValueError("width mismatch")
    return values[0].width

def resolve(width, drivers):
    drivers = tuple(drivers)
    if not drivers:
        return Bits.fill(width, "Z")
    if same_width(drivers) != width:
        raise ValueError("driver width mismatch")
    result = []
    for column in zip(*(v.text for v in drivers)):
        active = set(column) - {"Z"}
        result.append(next(iter(active)) if len(active) == 1 else ("Z" if not active else "X"))
    return Bits("".join(result))

def merge(a, b):
    same_width((a,b))
    return Bits("".join(x if x == y else "X" for x,y in zip(a.text,b.text)))

def gate(kind, *values):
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

def mux(a,b,select):
    same_width((a,b))
    if select.width != 1:
        raise ValueError("select width")
    return a if select.text=="0" else b if select.text=="1" else merge(a,b)

def tri(data, enable):
    return mux(Bits.fill(data.width,"Z"),data,enable)

def arithmetic(a,b,carry,subtract=False):
    w = same_width((a,b))
    if carry.width != 1:
        raise ValueError("carry width")
    if not all(v.known for v in (a,b,carry)):
        return Bits.fill(w), Bits("X"), Bits("X")
    x,y,c = a.number,b.number,carry.number
    raw = x-y-c if subtract else x+y+c
    result = Bits.unsigned(w,raw % (1<<w))
    flag = Bits(str(int(raw < 0 if subtract else raw >= 1<<w)))
    # Exact signed range of the mathematical sum/difference, including carry.
    signed = lambda n: n-(1<<w) if n & (1<<(w-1)) else n
    s = signed(x)-signed(y)-c if subtract else signed(x)+signed(y)+c
    overflow = Bits(str(int(not -(1<<(w-1)) <= s < (1<<(w-1)))))
    return result,flag,overflow

def zero_flag(v):
    return Bits("0" if "1" in v.text else "1" if v.known else "X")

def possible_edge(old,new,rising=True):
    if old == new:
        return "0"
    before,after = ("0","1") if rising else ("1","0")
    if old.text == before and new.text == after:
        return "1"
    if old.text in (before,"X","Z") and new.text in (after,"X","Z"):
        return "X"
    return "0"
