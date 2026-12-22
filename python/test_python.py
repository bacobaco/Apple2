# -*- coding: utf-8 -*-
"""
test_python.py - Emulateur 6502 minimal + suite de tests automatisee
                 pour verifier python.bin (Python //e assembleur 6502 pur).
"""

import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BIN_PATH = os.path.join(SCRIPT_DIR, "python.bin")
PYDATA_PATH = os.path.join(SCRIPT_DIR, "pydata.bin")
LABELS_PATH = os.path.join(SCRIPT_DIR, "labels.txt")
LOAD_ADDR = 0x0800
PROG_BUF = 0x7B80


def load_labels():
    labels = {}
    with open(LABELS_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if "=" in line and not line.startswith(";"):
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip()
                if v.startswith("$"):
                    try:
                        labels[k] = int(v[1:], 16)
                    except ValueError:
                        pass
    return labels


class CPU6502:
    """Emulateur 6502 exact avec stubs ROM Apple //e pour test headless."""

    def __init__(self, bin_data, load_addr=LOAD_ADDR):
        self.mem = bytearray(65536)
        self.mem[load_addr:load_addr + len(bin_data)] = bin_data
        self.a = 0
        self.x = 0
        self.y = 0
        self.sp = 0xFF
        self.pc = load_addr
        self.n = self.v = self.d = self.i = self.z = self.c = 0
        self.output = []
        self.input_queue = []
        self.steps = 0
        self.halted = False
        self.dos_cmds = []

        # Put RTS at stubbed ROM addresses
        for addr in (0xF800, 0xF864, 0xFB39, 0xFB40, 0xFC22, 0xFC42,
                     0xFC58, 0xFC9C, 0xFCA8, 0xFD0C, 0xFDED, 0x03D0):
            self.mem[addr] = 0x60  # RTS

        # Simulate Apple //e Language Card Bank 2 ($D000-$DFFF)
        if os.path.exists(PYDATA_PATH):
            with open(PYDATA_PATH, "rb") as f:
                pd = f.read()
            self.mem[0x2000:0x2000 + len(pd)] = pd
            self.mem[0xD000:0xD000 + len(pd)] = pd

    def feed_input(self, text):
        for ch in text:
            self.input_queue.append(ord(ch))

    def get_output(self):
        return "".join(self.output)

    def _set_nz(self, val):
        val &= 0xFF
        self.n = 1 if (val & 0x80) else 0
        self.z = 1 if (val == 0) else 0
        return val

    def _push(self, val):
        self.mem[0x0100 + self.sp] = val & 0xFF
        self.sp = (self.sp - 1) & 0xFF

    def _pop(self):
        self.sp = (self.sp + 1) & 0xFF
        return self.mem[0x0100 + self.sp]

    def _status(self, b=0):
        return ((self.n << 7) | (self.v << 6) | 0x20 | (b << 4) |
                (self.d << 3) | (self.i << 2) | (self.z << 1) | self.c)

    def _set_status(self, s):
        self.n = (s >> 7) & 1
        self.v = (s >> 6) & 1
        self.d = (s >> 3) & 1
        self.i = (s >> 2) & 1
        self.z = (s >> 1) & 1
        self.c = s & 1

    def _read16(self, addr):
        return self.mem[addr] | (self.mem[(addr + 1) & 0xFFFF] << 8)

    def _read16_zp(self, addr):
        return self.mem[addr & 0xFF] | (self.mem[(addr + 1) & 0xFF] << 8)

    def _adc(self, val):
        res = self.a + val + self.c
        self.v = 1 if ((~(self.a ^ val) & (self.a ^ res)) & 0x80) else 0
        self.c = 1 if res > 0xFF else 0
        self.a = self._set_nz(res)

    def _sbc(self, val):
        self._adc(val ^ 0xFF)

    def _cmp(self, reg, val):
        res = reg - val
        self.c = 1 if reg >= val else 0
        self._set_nz(res)

    def _handle_rom(self):
        pc = self.pc
        if pc == 0xFDED:  # COUT
            ch = self.a & 0x7F
            if ch == 0x0D:
                self.output.append("\n")
            elif ch == 0x04:
                self.output.append("<^D>")
            elif ch >= 0x20 or ch == 0x0A:
                self.output.append(chr(ch))
            if self.mem[0x24] < 39:
                self.mem[0x24] += 1
            if ch == 0x0D:
                self.mem[0x24] = 0
            return True
        if pc == 0xFD0C:  # RDKEY
            if self.input_queue:
                ch = self.input_queue.pop(0)
                if ch == 0x0A:
                    ch = 0x0D
                self.a = ch | 0x80
                return True
            else:
                self.halted = True
                return True
        if pc == 0xFC58:  # HOME
            self.mem[0x24] = 0
            self.mem[0x25] = 0
            return True
        if pc in (0xFC22, 0xFC42, 0xFC9C, 0xFB39, 0xFB40, 0xF864, 0xF800, 0xFCA8):
            return True
        if pc == 0x03D0:  # DOS_WARM
            self.halted = True
            return True
        return False

    def call(self, addr, max_steps=5_000_000):
        # Sentinel return address $0000 with BRK
        self.mem[0x0000] = 0x00
        self._push(0xFF)
        self._push(0xFE)
        self.mem[0xFFFE] = 0x00  # BRK sentinel via pc==0xFFFF
        self.mem[0xFFFF] = 0x00
        self.pc = addr
        self.halted = False
        self.steps = 0
        while not self.halted and self.steps < max_steps:
            if self.pc == 0xFFFF:
                return True
            if self._handle_rom():
                # Simulate RTS from stub
                lo = self._pop()
                hi = self._pop()
                self.pc = ((hi << 8) | lo) + 1
                if self.pc == 0xFFFF:
                    return True
                continue
            self._step()
            self.steps += 1
        if self.steps >= max_steps:
            raise TimeoutError(f"6502 exceeded {max_steps} steps at PC=${self.pc:04X}")
        return False

    def _step(self):
        pc = self.pc
        op = self.mem[pc]
        self.pc = (pc + 1) & 0xFFFF
        # Addressing helpers
        def imm():
            v = self.mem[self.pc]; self.pc = (self.pc + 1) & 0xFFFF; return v
        def zp():
            a = self.mem[self.pc]; self.pc = (self.pc + 1) & 0xFFFF; return a
        def zpx():
            return (zp() + self.x) & 0xFF
        def zpy():
            return (zp() + self.y) & 0xFF
        def ab():
            a = self._read16(self.pc); self.pc = (self.pc + 2) & 0xFFFF; return a
        def abx():
            return (ab() + self.x) & 0xFFFF
        def aby():
            return (ab() + self.y) & 0xFFFF
        def indx():
            return self._read16_zp((zp() + self.x) & 0xFF)
        def indy():
            return (self._read16_zp(zp()) + self.y) & 0xFFFF
        def branch(cond):
            off = imm()
            if cond:
                if off & 0x80:
                    off -= 256
                self.pc = (self.pc + off) & 0xFFFF

        # Decode standard 6502 opcodes
        if op == 0x00:  # BRK
            self.halted = True
        elif op == 0xEA:  # NOP
            pass
        # ORA
        elif op == 0x09: self.a = self._set_nz(self.a | imm())
        elif op == 0x05: self.a = self._set_nz(self.a | self.mem[zp()])
        elif op == 0x15: self.a = self._set_nz(self.a | self.mem[zpx()])
        elif op == 0x0D: self.a = self._set_nz(self.a | self.mem[ab()])
        elif op == 0x1D: self.a = self._set_nz(self.a | self.mem[abx()])
        elif op == 0x19: self.a = self._set_nz(self.a | self.mem[aby()])
        elif op == 0x01: self.a = self._set_nz(self.a | self.mem[indx()])
        elif op == 0x11: self.a = self._set_nz(self.a | self.mem[indy()])
        # AND
        elif op == 0x29: self.a = self._set_nz(self.a & imm())
        elif op == 0x25: self.a = self._set_nz(self.a & self.mem[zp()])
        elif op == 0x35: self.a = self._set_nz(self.a & self.mem[zpx()])
        elif op == 0x2D: self.a = self._set_nz(self.a & self.mem[ab()])
        elif op == 0x3D: self.a = self._set_nz(self.a & self.mem[abx()])
        elif op == 0x39: self.a = self._set_nz(self.a & self.mem[aby()])
        elif op == 0x21: self.a = self._set_nz(self.a & self.mem[indx()])
        elif op == 0x31: self.a = self._set_nz(self.a & self.mem[indy()])
        # EOR
        elif op == 0x49: self.a = self._set_nz(self.a ^ imm())
        elif op == 0x45: self.a = self._set_nz(self.a ^ self.mem[zp()])
        elif op == 0x55: self.a = self._set_nz(self.a ^ self.mem[zpx()])
        elif op == 0x4D: self.a = self._set_nz(self.a ^ self.mem[ab()])
        elif op == 0x5D: self.a = self._set_nz(self.a ^ self.mem[abx()])
        elif op == 0x59: self.a = self._set_nz(self.a ^ self.mem[aby()])
        elif op == 0x41: self.a = self._set_nz(self.a ^ self.mem[indx()])
        elif op == 0x51: self.a = self._set_nz(self.a ^ self.mem[indy()])
        # ADC
        elif op == 0x69: self._adc(imm())
        elif op == 0x65: self._adc(self.mem[zp()])
        elif op == 0x75: self._adc(self.mem[zpx()])
        elif op == 0x6D: self._adc(self.mem[ab()])
        elif op == 0x7D: self._adc(self.mem[abx()])
        elif op == 0x79: self._adc(self.mem[aby()])
        elif op == 0x61: self._adc(self.mem[indx()])
        elif op == 0x71: self._adc(self.mem[indy()])
        # SBC
        elif op == 0xE9: self._sbc(imm())
        elif op == 0xE5: self._sbc(self.mem[zp()])
        elif op == 0xF5: self._sbc(self.mem[zpx()])
        elif op == 0xED: self._sbc(self.mem[ab()])
        elif op == 0xFD: self._sbc(self.mem[abx()])
        elif op == 0xF9: self._sbc(self.mem[aby()])
        elif op == 0xE1: self._sbc(self.mem[indx()])
        elif op == 0xF1: self._sbc(self.mem[indy()])
        # LDA
        elif op == 0xA9: self.a = self._set_nz(imm())
        elif op == 0xA5: self.a = self._set_nz(self.mem[zp()])
        elif op == 0xB5: self.a = self._set_nz(self.mem[zpx()])
        elif op == 0xAD: self.a = self._set_nz(self.mem[ab()])
        elif op == 0xBD: self.a = self._set_nz(self.mem[abx()])
        elif op == 0xB9: self.a = self._set_nz(self.mem[aby()])
        elif op == 0xA1: self.a = self._set_nz(self.mem[indx()])
        elif op == 0xB1: self.a = self._set_nz(self.mem[indy()])
        # LDX
        elif op == 0xA2: self.x = self._set_nz(imm())
        elif op == 0xA6: self.x = self._set_nz(self.mem[zp()])
        elif op == 0xB6: self.x = self._set_nz(self.mem[zpy()])
        elif op == 0xAE: self.x = self._set_nz(self.mem[ab()])
        elif op == 0xBE: self.x = self._set_nz(self.mem[aby()])
        # LDY
        elif op == 0xA0: self.y = self._set_nz(imm())
        elif op == 0xA4: self.y = self._set_nz(self.mem[zp()])
        elif op == 0xB4: self.y = self._set_nz(self.mem[zpx()])
        elif op == 0xAC: self.y = self._set_nz(self.mem[ab()])
        elif op == 0xBC: self.y = self._set_nz(self.mem[abx()])
        # STA
        elif op == 0x85: self.mem[zp()] = self.a
        elif op == 0x95: self.mem[zpx()] = self.a
        elif op == 0x8D: self.mem[ab()] = self.a
        elif op == 0x9D: self.mem[abx()] = self.a
        elif op == 0x99: self.mem[aby()] = self.a
        elif op == 0x81: self.mem[indx()] = self.a
        elif op == 0x91: self.mem[indy()] = self.a
        # STX
        elif op == 0x86: self.mem[zp()] = self.x
        elif op == 0x96: self.mem[zpy()] = self.x
        elif op == 0x8E: self.mem[ab()] = self.x
        # STY
        elif op == 0x84: self.mem[zp()] = self.y
        elif op == 0x94: self.mem[zpx()] = self.y
        elif op == 0x8C: self.mem[ab()] = self.y
        # CMP
        elif op == 0xC9: self._cmp(self.a, imm())
        elif op == 0xC5: self._cmp(self.a, self.mem[zp()])
        elif op == 0xD5: self._cmp(self.a, self.mem[zpx()])
        elif op == 0xCD: self._cmp(self.a, self.mem[ab()])
        elif op == 0xDD: self._cmp(self.a, self.mem[abx()])
        elif op == 0xD9: self._cmp(self.a, self.mem[aby()])
        elif op == 0xC1: self._cmp(self.a, self.mem[indx()])
        elif op == 0xD1: self._cmp(self.a, self.mem[indy()])
        # CPX
        elif op == 0xE0: self._cmp(self.x, imm())
        elif op == 0xE4: self._cmp(self.x, self.mem[zp()])
        elif op == 0xEC: self._cmp(self.x, self.mem[ab()])
        # CPY
        elif op == 0xC0: self._cmp(self.y, imm())
        elif op == 0xC4: self._cmp(self.y, self.mem[zp()])
        elif op == 0xCC: self._cmp(self.y, self.mem[ab()])
        # BIT
        elif op == 0x24:
            v = self.mem[zp()]
            self.n = 1 if (v & 0x80) else 0
            self.v = 1 if (v & 0x40) else 0
            self.z = 1 if ((self.a & v) == 0) else 0
        elif op == 0x2C:
            v = self.mem[ab()]
            self.n = 1 if (v & 0x80) else 0
            self.v = 1 if (v & 0x40) else 0
            self.z = 1 if ((self.a & v) == 0) else 0
        # INC / DEC / INX / DEX / INY / DEY
        elif op in (0xE6, 0xF6, 0xEE, 0xFE):
            a = zp() if op == 0xE6 else zpx() if op == 0xF6 else ab() if op == 0xEE else abx()
            self.mem[a] = self._set_nz((self.mem[a] + 1) & 0xFF)
        elif op in (0xC6, 0xD6, 0xCE, 0xDE):
            a = zp() if op == 0xC6 else zpx() if op == 0xD6 else ab() if op == 0xCE else abx()
            self.mem[a] = self._set_nz((self.mem[a] - 1) & 0xFF)
        elif op == 0xE8: self.x = self._set_nz((self.x + 1) & 0xFF)
        elif op == 0xCA: self.x = self._set_nz((self.x - 1) & 0xFF)
        elif op == 0xC8: self.y = self._set_nz((self.y + 1) & 0xFF)
        elif op == 0x88: self.y = self._set_nz((self.y - 1) & 0xFF)
        # Shifts: ASL, LSR, ROL, ROR
        elif op == 0x0A: self.c = (self.a >> 7) & 1; self.a = self._set_nz((self.a << 1) & 0xFF)
        elif op in (0x06, 0x16, 0x0E, 0x1E):
            a = zp() if op == 0x06 else zpx() if op == 0x16 else ab() if op == 0x0E else abx()
            v = self.mem[a]; self.c = (v >> 7) & 1; self.mem[a] = self._set_nz((v << 1) & 0xFF)
        elif op == 0x4A: self.c = self.a & 1; self.a = self._set_nz(self.a >> 1)
        elif op in (0x46, 0x56, 0x4E, 0x5E):
            a = zp() if op == 0x46 else zpx() if op == 0x56 else ab() if op == 0x4E else abx()
            v = self.mem[a]; self.c = v & 1; self.mem[a] = self._set_nz(v >> 1)
        elif op == 0x2A:
            c = self.c; self.c = (self.a >> 7) & 1; self.a = self._set_nz(((self.a << 1) | c) & 0xFF)
        elif op in (0x26, 0x36, 0x2E, 0x3E):
            a = zp() if op == 0x26 else zpx() if op == 0x36 else ab() if op == 0x2E else abx()
            v = self.mem[a]; c = self.c; self.c = (v >> 7) & 1; self.mem[a] = self._set_nz(((v << 1) | c) & 0xFF)
        elif op == 0x6A:
            c = self.c; self.c = self.a & 1; self.a = self._set_nz((self.a >> 1) | (c << 7))
        elif op in (0x66, 0x76, 0x6E, 0x7E):
            a = zp() if op == 0x66 else zpx() if op == 0x76 else ab() if op == 0x6E else abx()
            v = self.mem[a]; c = self.c; self.c = v & 1; self.mem[a] = self._set_nz((v >> 1) | (c << 7))
        # Transfers
        elif op == 0xAA: self.x = self._set_nz(self.a)
        elif op == 0x8A: self.a = self._set_nz(self.x)
        elif op == 0xA8: self.y = self._set_nz(self.a)
        elif op == 0x98: self.a = self._set_nz(self.y)
        elif op == 0xBA: self.x = self._set_nz(self.sp)
        elif op == 0x9A: self.sp = self.x
        # Stack
        elif op == 0x48: self._push(self.a)
        elif op == 0x68: self.a = self._set_nz(self._pop())
        elif op == 0x08: self._push(self._status(1))
        elif op == 0x28: self._set_status(self._pop())
        # Branches
        elif op == 0x10: branch(self.n == 0)
        elif op == 0x30: branch(self.n == 1)
        elif op == 0x50: branch(self.v == 0)
        elif op == 0x70: branch(self.v == 1)
        elif op == 0x90: branch(self.c == 0)
        elif op == 0xB0: branch(self.c == 1)
        elif op == 0xD0: branch(self.z == 0)
        elif op == 0xF0: branch(self.z == 1)
        # Flags
        elif op == 0x18: self.c = 0
        elif op == 0x38: self.c = 1
        elif op == 0x58: self.i = 0
        elif op == 0x78: self.i = 1
        elif op == 0xB8: self.v = 0
        elif op == 0xD8: self.d = 0
        elif op == 0xF8: self.d = 1
        # Jumps / Calls
        elif op == 0x4C: self.pc = ab()
        elif op == 0x6C:
            ptr = ab()
            # Authentic 6502 page-boundary bug not triggered unless xxFF
            lo = self.mem[ptr]
            hi = self.mem[(ptr & 0xFF00) | ((ptr + 1) & 0x00FF)]
            self.pc = lo | (hi << 8)
        elif op == 0x20:
            tgt = ab()
            ret = (self.pc - 1) & 0xFFFF
            self._push(ret >> 8)
            self._push(ret & 0xFF)
            self.pc = tgt
        elif op == 0x60:
            lo = self._pop()
            hi = self._pop()
            self.pc = ((hi << 8) | lo) + 1
        else:
            raise RuntimeError(f"Illegal opcode ${op:02X} at PC=${pc:04X}")


def run_code(bin_data, labels, code, stdin="", check_err=True):
    cpu = CPU6502(bin_data)
    if stdin:
        cpu.feed_input(stdin)
    raw = code.encode("ascii") + b"\x00"
    cpu.mem[PROG_BUF:PROG_BUF + len(raw)] = raw
    cpu.call(labels["rng_init"])
    cpu.call(labels["run_program"])
    err = cpu.mem[labels["err_code"]]
    if err and check_err:
        cpu.call(labels["print_error"])
    elif err:
        cpu.call(labels["print_error"])
    return cpu.get_output(), err


TESTS = [
    ("Arithmetique base & precedence",
     "print(2 + 3 * 4)\nprint((2 + 3) * 4)\nprint(2 ** 3 ** 2)\nprint(-7 // 2, -7 % 2)\nprint(0xFF, 0b1010)\n",
     "14\n20\n512\n-4 1\n255 10\n"),

    ("Bitwise & shifts",
     "print(0xF0 & 0x3C, 0xF0 | 0x0F, 0xFF ^ 0xAA, 1 << 10, 1024 >> 3, ~0)\n",
     "48 255 85 1024 128 -1\n"),

    ("Entiers 24 bits signes",
     "a = 1000000\nb = 234567\nprint(a + b, a - 1500000)\nprint(1000 * 1000)\n",
     "1234567 -500000\n1000000\n"),

    ("Chaines & escapes & slicing",
     's = "Hello"\nprint(s + " " + "World!")\nprint("ab" * 3)\nprint(s[0], s[-1], s[1:4], s[:2], s[3:])\nprint(s.upper(), s.lower())\nprint("el" in s, "zz" not in s)\nprint("L1\\nL2")\n',
     "Hello World!\nababab\nH o ell He lo\nHELLO hello\nTrue True\nL1\nL2\n"),

    ("Booleens & court-circuit",
     "print(True and False, True or False, not False)\nprint(0 != 0 and 10 // 0 > 1)\nprint(1 == True, 0 == False)\nprint(3 < 5, 5 <= 5, 7 > 9, 7 >= 7)\n",
     "False True True\nFalse\nTrue True\nTrue True False True\n"),

    ("Listes & methodes",
     "a = [10, 20, 30]\na.append(40)\na[1] = 25\nprint(a)\nprint(a.pop(), len(a), sum(a))\nprint(min(a), max(a))\nprint(25 in a, 99 in a)\nprint(a + [1, 2])\nprint(a[1:3])\na.clear()\nprint(len(a), a)\n",
     "[10, 25, 30, 40]\n40 3 65\n10 30\nTrue False\n[10, 25, 30, 1, 2]\n[25, 30]\n0 []\n"),

    ("If / Elif / Else imbriques",
     "for x in range(1, 5):\n  if x == 1:\n    print('un')\n  elif x == 2:\n    print('deux')\n  elif x == 3:\n    print('trois')\n  else:\n    print('autre')\n",
     "un\ndeux\ntrois\nautre\n"),

    ("If False imbrique (skip)",
     "if False:\n  if True:\n    print('NO1')\n  else:\n    print('NO2')\nelse:\n  print('OK')\n",
     "OK\n"),

    ("While / Break / Continue",
     "i = 0\nwhile i < 8:\n  i += 1\n  if i == 3:\n    continue\n  if i == 6:\n    break\n  print(i, end=' ')\nprint()\n",
     "1 2 4 5 \n"),

    ("For range negatif & str & list",
     "for i in range(10, 0, -3):\n  print(i, end=',')\nprint()\nfor c in 'Py':\n  print(c, end='-')\nprint()\nfor v in [7, 8, 9]:\n  print(v, end='')\nprint()\n",
     "10,7,4,1,\nP-y-\n789\n"),

    ("Fonctions & recursion (fact/fib)",
     "def fact(n):\n  if n <= 1:\n    return 1\n  return n * fact(n - 1)\ndef fib(n):\n  if n <= 1:\n    return n\n  return fib(n-1) + fib(n-2)\nprint(fact(6), fact(8))\nfor i in range(10):\n  print(fib(i), end=' ')\nprint()\n",
     "720 40320\n0 1 1 2 3 5 8 13 21 34 \n"),

    ("Recursion profonde (30 niveaux, HW stack paging)",
     "def s(n):\n  if n <= 0:\n    return 0\n  return n + s(n - 1)\nprint(s(30))\n",
     "465\n"),

    ("RecursionError propre (profondeur 32)",
     "def r(n):\n  if n <= 0:\n    return 0\n  return 1 + r(n - 1)\nprint(r(32))\n",
     "RecursionError (ligne 4)\n"),

    ("Caps Lock Apple //e (majuscules builtins & mots-cles)",
     "FOR I IN RANGE(3):\n  PRINT(I, END=' ')\nPRINT()\nGR()\nCOLOR(9)\nPLOT(5, 5)\nPRINT(LEN('ABC'), ABS(-7))\n",
     "0 1 2 \n3 7\n"),

    ("HGR 280x192 (hgr, hcolor, hplot, hline, hclear)",
     "HGR()\nHCOLOR(5)\nHPLOT(0, 0)\nHPLOT(0, 0, 279, 159)\nHLINE(279, 0, 0, 159)\nHCLEAR(0)\nHCOLOR(3)\nHPLOT(10, 10, 20, 10)\nPRINT('HGR OK')\n",
     "HGR OK\n"),

    ("Aleatoire rnd(n) et rnd(a, b) inclusif",
     "ok = True\nfor i in range(40):\n  x = rnd(10)\n  if x < 0 or x >= 10:\n    ok = False\n  d = rnd(1, 6)\n  if d < 1 or d > 6:\n    ok = False\n  n = rnd(-5, 5)\n  if n < -5 or n > 5:\n    ok = False\nprint(ok)\n",
     "True\n"),

    ("Aleatoire qualite: rnd(8) couvre 0..7, rnd(2) 0 et 1, rnd(280) pair/impair",
     "c = [0, 0, 0, 0, 0, 0, 0, 0]\nb0 = 0\nb1 = 0\nodd = 0\neven = 0\nfor i in range(120):\n  k = rnd(8)\n  c[k] = c[k] + 1\n  if rnd(2) == 0:\n    b0 += 1\n  else:\n    b1 += 1\n  if rnd(280) % 2 == 0:\n    even += 1\n  else:\n    odd += 1\nok = True\nfor v in c:\n  if v == 0:\n    ok = False\nprint(ok, b0 > 30 and b1 > 30, odd > 30 and even > 30)\n",
     "True True True\n"),

    ("Aleatoire rnd(10, 5) -> ValueError",
     "print(rnd(10, 5))\n",
     "ValueError (ligne 1)\n"),

    ("Tuples: literaux, print, index, slice, concat, ==, for",
     "t0 = ()\nt1 = (42,)\nt2 = (1, 'a', True, None)\nprint(t0, t1, t2)\nprint(t2[0], t2[-1], t2[1:3])\nprint(t1 + (99, 100))\nprint((1, (2, 3)) == (1, (2, 3)), (1, 2) == (1, 3))\nprint('a' in t2, 'z' not in t2, len(t0), len(t1), len(t2))\nprint(bool(()), bool((0,)), type(t2))\nprint(sum((10, 20, 30)), min((5, 2, 9)), max((5, 2, 9)))\nfor x in (7, 8, 9):\n  print(x, end='')\nprint()\nprint(tuple([1, 2]), tuple('hi'), list((3, 4)))\n",
     "() (42,) (1, 'a', True, None)\n1 None ('a', True)\n(42, 99, 100)\nTrue False\nTrue True 0 1 4\nFalse True tuple\n60 2 9\n789\n(1, 2) ('h', 'i') [3, 4]\n"),

    ("Tuples immuables: t[0]=5 -> TypeError",
     "t = (1, 2, 3)\nt[0] = 5\n",
     "TypeError (ligne 2)\n"),

    ("Tuples+list -> TypeError",
     "print((1, 2) + [3, 4])\n",
     "TypeError (ligne 1)\n"),

    ("Dicts: literaux, get/set, update, grow, keys/values, pop, clear",
     "d = {}\nprint(d, len(d), bool(d), type(d))\nd = {'a': 1, 'b': 2, 'a': 9}\nd['c'] = 3\nd['d'] = 4\nd['e'] = 5\nd['f'] = 6\nprint(d['a'], d['f'], len(d), bool(d))\nprint('b' in d, 'z' not in d)\nprint(d.get('b'), d.get('z'), d.get('z', 99))\nprint(d.keys())\nprint(d.values())\nprint(d.pop('b'), d.pop('z', -1), len(d))\nfor k in d:\n  print(k, end=' ')\nprint()\nd.clear()\nprint(d, len(d))\n",
     "{} 0 False dict\n9 6 6 True\nTrue True\n2 None 99\n['a', 'b', 'c', 'd', 'e', 'f']\n[9, 2, 3, 4, 5, 6]\n2 -1 5\na c d e f \n{} 0\n"),

    ("Dicts: cles tuple, int, bool, None & dict imbriques",
     "d = {(1, 2): 'pt', 10: 'dix', None: 'rien'}\nprint(d[(1, 2)], d[10], d[None])\nprint((1, 2) in d, (9, 9) in d)\nn = {'x': {'y': 42}}\nprint(n['x']['y'])\n",
     "pt dix rien\nTrue False\n42\n"),

    ("Dict KeyError lecture & pop",
     "d = {'a': 1}\nprint(d['zzz'])\n",
     "KeyError (ligne 2)\n"),

    ("Dict KeyError pop",
     "d = {'a': 1}\nprint(d.pop('zzz'))\n",
     "KeyError (ligne 2)\n"),

    ("Dict cle mutable list -> TypeError",
     "d = {}\nd[[1, 2]] = 3\n",
     "TypeError (ligne 2)\n"),

    ("Dict literal cle mutable dict -> TypeError",
     "d = {{}: 1}\n",
     "TypeError (ligne 1)\n"),

    ("list(dict) retourne les cles",
     "print(list({'k1': 1, 'k2': 2}))\n",
     "['k1', 'k2']\n"),

    ("Isolation BLK_STK: def appelant def depuis for/if/while",
     "E = [0, 1, 2]\ndef bl(v):\n  for j in E:\n    if j == v:\n      return j * 10\n  return -1\ndef outer():\n  s = 0\n  for i in E:\n    if i >= 0:\n      s += bl(i)\n  return s\nprint(outer())\n",
     "30\n"),

    ("Boucle for/while en fin de def",
     "def f():\n  for i in [1, 2, 3]:\n    print(i, end='')\nprint('>')\nf()\nprint('<')\n",
     ">\n123<\n"),

    ("Portee & global",
     "g = 10\ndef inc_g(d):\n  global g\n  g += d\n  return g\ndef shadow():\n  g = 999\n  return g\nprint(shadow(), g, inc_g(5), g)\n",
     "999 10 15 15\n"),

    ("Builtins chr/ord/hex/bin/type/int/str",
     "print(chr(65), ord('A'), hex(255), bin(13))\nprint(type(1), type('a'), type(True), type([]), type(None))\nprint(int('-42') + 50, str(123) + '!')\nprint(abs(-17), pow(3, 5), list(range(3)))\n",
     "A 65 0xFF 0b1101\nint str bool list NoneType\n8 123!\n17 243 [0, 1, 2]\n"),

    ("Multi-instructions ';'",
     "x = 3; y = 4; print(x * x + y * y)\n",
     "25\n"),

    ("Erreurs propres avec ligne",
     "x = 1\ny = 10 // 0\n",
     "ZeroDivisionError (ligne 2)\n"),

    ("NameError",
     "print(inconnu)\n",
     "NameError (ligne 1)\n"),

    ("IndexError",
     "a = [1, 2]\nprint(a[5])\n",
     "IndexError (ligne 2)\n"),
]


def test_demo(bin_data, labels, idx, expected_contains):
    cpu = CPU6502(bin_data)
    cpu.a = idx
    cpu.call(labels["load_demo"])
    cpu.call(labels["run_program"])
    err = cpu.mem[labels["err_code"]]
    if err:
        cpu.call(labels["print_error"])
    out = cpu.get_output()
    ok = (err == 0) and (expected_contains in out)
    return ok, out


def main():
    with open(BIN_PATH, "rb") as f:
        bin_data = f.read()
    labels = load_labels()

    passed = 0
    failed = 0
    for name, code, expected in TESTS:
        try:
            out, err = run_code(bin_data, labels, code)
            if out == expected:
                print(f"[PASS] {name}")
                passed += 1
            else:
                print(f"[FAIL] {name}")
                print(f"   Expected: {expected!r}")
                print(f"   Got:      {out!r} (err={err})")
                failed += 1
        except Exception as e:
            print(f"[CRASH] {name}: {e}")
            failed += 1

    # Demos test
    for idx, name, needle in [
        (1, "Demo 2: fibo", "0 1 1 2 3 5 8 13 21 34 55 89"),
        (2, "Demo 3: primes", "Trouves: 25"),
        (3, "Demo 4: fizzbuzz", "FizzBuzz"),
    ]:
        try:
            ok, out = test_demo(bin_data, labels, idx, needle)
            if ok:
                print(f"[PASS] {name}")
                passed += 1
            else:
                print(f"[FAIL] {name}: got {out!r}")
                failed += 1
        except Exception as e:
            print(f"[CRASH] {name}: {e}")
            failed += 1

    print(f"\nResultat: {passed} PASS, {failed} FAIL / {passed + failed}")
    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()
