; ============================================================================
; pydata.asm - Demos Python //e stockees en Language Card Bank 2 ($D000-$D7FF)
;              Assemble separement -> pydata.bin (* = $D000)
;              Charge par HELLO en $2000 puis copie vers $D000 au demarrage
; ============================================================================

    .cpu "6502"

LC_DEMOS_BASE = $D000
    * = LC_DEMOS_BASE

DEMO_COUNT = 7

lc_demo_names:
    .word dn_0, dn_1, dn_2, dn_3, dn_4, dn_5, dn_6
lc_demo_ptrs:
    .word dm_hello, dm_fibo, dm_primes, dm_fizz, dm_guess, dm_art, dm_hgr
lc_err_msgs:
    .word em_none, em_syn, em_name, em_type, em_idx, em_zdiv, em_val
    .word em_ovf, em_mem, em_ind, em_brk, em_rec, em_argc, em_int, em_ret, em_dos
    .word em_key
lc_meta:
    .word s_lc_banner, s_lc_help

em_none: .null "OK"
em_syn:  .null "SyntaxError"
em_name: .null "NameError"
em_type: .null "TypeError"
em_idx:  .null "IndexError"
em_zdiv: .null "ZeroDivisionError"
em_val:  .null "ValueError"
em_ovf:  .null "OverflowError"
em_mem:  .null "MemoryError"
em_ind:  .null "IndentationError"
em_brk:  .null "BreakError"
em_rec:  .null "RecursionError"
em_argc: .null "TypeError: nb args"
em_int:  .null "KeyboardInterrupt"
em_ret:  .null "SyntaxError: return"
em_dos:  .null "DOSError"
em_key:  .null "KeyError"

s_lc_banner:
    .text "========================================", $0A
    .text "  Python //e  v1.0  (100% 6502 ASM)    ", $0A
    .text "  Apple //e - 24-bit int / def / dict  ", $0A
    .text "========================================", $0A
    .text "Tapez 'help', 'edit', 'demos' ou code.", $0A, $0A, 0

s_lc_help:
    .text "--- REPL ---", $0A
    .text "edit: editeur  run: executer", $0A
    .text "list: lister   new: effacer", $0A
    .text "demos / demo N (1..7)", $0A
    .text "save/load NOM (.PY DOS 3.3)", $0A
    .text "cat: disque  mem: RAM  quit: DOS", $0A
    .text "--- Python ---", $0A
    .text "int24 str bool list tuple dict", $0A
    .text "if/elif/else while for..in def", $0A
    .text "return break continue global", $0A
    .text "print input len range int str", $0A
    .text "abs min max sum chr ord hex bin", $0A
    .text "type list tuple dict pow", $0A
    .text "--- Apple //e ---", $0A
    .text "cls gr text color plot htab vtab", $0A
    .text "hgr hcolor hplot hline hclear", $0A
    .text "peek poke beep tone key wait rnd", $0A, 0

dn_0: .null "1. hello    - Salutation & boucle for"
dn_1: .null "2. fibo     - Fibonacci recursif (def)"
dn_2: .null "3. primes   - Nombres premiers & liste"
dn_3: .null "4. fizzbuzz - FizzBuzz (if/elif/else)"
dn_4: .null "5. guess    - Jeu du nombre mystere"
dn_5: .null "6. art      - Graphisme Lo-Res //e"
dn_6: .null "7. hgr      - Etoile Hi-Res 280x192"

dm_hello:
    .text "# Demo 1: Hello Apple //e!", $0A
    .text "nom = input('Ton prenom: ')", $0A
    .text "print('Bonjour,', nom, '!')", $0A
    .text "for i in range(1, 6):", $0A
    .text "  print('Compte:', i)", $0A
    .byte 0

dm_fibo:
    .text "# Demo 2: Fibonacci recursif", $0A
    .text "def fib(n):", $0A
    .text "  if n <= 1:", $0A
    .text "    return n", $0A
    .text "  return fib(n-1) + fib(n-2)", $0A
    .text "for i in range(12):", $0A
    .text "  print(fib(i), end=' ')", $0A
    .text "print()", $0A
    .byte 0

dm_primes:
    .text "# Premiers < 100", $0A
    .text "p = []", $0A
    .text "for n in range(2, 100):", $0A
    .text "  ok = True", $0A
    .text "  d = 2", $0A
    .text "  while d * d <= n:", $0A
    .text "    if n % d == 0:", $0A
    .text "      ok = False", $0A
    .text "      break", $0A
    .text "    d += 1", $0A
    .text "  if ok:", $0A
    .text "    p.append(n)", $0A
    .text "print('Trouves:', len(p))", $0A
    .text "print(p)", $0A
    .byte 0

dm_fizz:
    .text "# Demo 4: FizzBuzz 1..20", $0A
    .text "for i in range(1, 21):", $0A
    .text "  if i % 15 == 0:", $0A
    .text "    print('FizzBuzz')", $0A
    .text "  elif i % 3 == 0:", $0A
    .text "    print('Fizz')", $0A
    .text "  elif i % 5 == 0:", $0A
    .text "    print('Buzz')", $0A
    .text "  else:", $0A
    .text "    print(i)", $0A
    .byte 0

dm_guess:
    .text "# Nombre mystere 1..50", $0A
    .text "secret = rnd(1, 50)", $0A
    .text "essais = 0", $0A
    .text "print('Devine un nombre 1..50!')", $0A
    .text "while True:", $0A
    .text "  g = int(input('? '))", $0A
    .text "  essais += 1", $0A
    .text "  if g == secret:", $0A
    .text "    print('Bravo en', essais, 'coups!')", $0A
    .text "    break", $0A
    .text "  elif g < secret:", $0A
    .text "    print('Plus grand!')", $0A
    .text "  else:", $0A
    .text "    print('Plus petit!')", $0A
    .byte 0

dm_art:
    .text "# Demo 6: Art Lo-Res Apple //e!", $0A
    .text "gr()", $0A
    .text "for r in range(20):", $0A
    .text "  color(r % 15 + 1)", $0A
    .text "  for x in range(r, 40 - r):", $0A
    .text "    plot(x, r)", $0A
    .text "    plot(x, 39 - r)", $0A
    .text "  for y in range(r, 40 - r):", $0A
    .text "    plot(r, y)", $0A
    .text "    plot(39 - r, y)", $0A
    .text "  tone(40 + r * 5, 18)", $0A
    .text "input('Entree pour texte...')", $0A
    .text "text()", $0A
    .byte 0

dm_hgr:
    .text "# Demo 7: Etoile Hi-Res 280x192!", $0A
    .text "hgr()", $0A
    .text "c = (1, 2, 5, 6, 3)", $0A
    .text "hcolor(3)", $0A
    .text "hplot(0, 0, 279, 0)", $0A
    .text "hplot(279, 0, 279, 159)", $0A
    .text "hplot(279, 159, 0, 159)", $0A
    .text "hplot(0, 159, 0, 0)", $0A
    .text "for i in range(0, 160, 8):", $0A
    .text "  hcolor(c[i // 8 % 5])", $0A
    .text "  x = i * 279 // 159", $0A
    .text "  hplot(0, i, x, 159)", $0A
    .text "  hplot(279, 159 - i, 279 - x, 0)", $0A
    .text "input('Entree pour texte...')", $0A
    .text "text()", $0A
    .byte 0

PYDATA_END = *
    .cerror PYDATA_END > $DC00, "PYDATA depasse 3 Ko ($DC00) !"
