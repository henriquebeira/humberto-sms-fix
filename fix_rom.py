import struct

INPUT_ROM = "jogo.sms"
OUTPUT_ROM = "jogo_blastem_fix.sms"

def calcular_checksum_sms(data, tamanho_calculo):
    checksum = 0
    for i in range(tamanho_calculo):
        if 0x7FF0 <= i <= 0x7FFF:
            continue
        checksum = (checksum + data[i]) & 0xFFFF
    return checksum

with open(INPUT_ROM, "rb") as f:
    rom = bytearray(f.read())

# 1. Corrige o tamanho no Header TMR SEGA (0x7FFF: 0x4C -> 0x4E para 64KB)
rom[0x7FFF] = 0x4E
print("1. Header 0x7FFF ajustado para 0x4E (64KB).")

# 2. Substitui o OTIR rápido de LoadPalette pelo loop seguro do seu fix do GTA 6!
# Padrão original de LoadPalette:
# F5 C5 E5 79 D3 BF 3E C0 D3 BF 0E BE ED B3 E1 C1 F1 C9
load_palette_orig = bytearray([
    0xF5, 0xC5, 0xE5, 0x79, 0xD3, 0xBF, 0x3E, 0xC0, 0xD3, 0xBF,
    0x0E, 0xBE, 0xED, 0xB3, 0xE1, 0xC1, 0xF1, 0xC9
])
# Novo loop seguro (exatamente os mesmos 18 bytes! Encaixa sem deslocar nada!):
# F5 C5 E5 79 D3 BF 3E C0 D3 BF 7E D3 BE 23 10 FA E1 C1 F1 C9 (20 bytes -> usamos espaço livre se precisar)
idx_pal = rom.find(load_palette_orig)
if idx_pal != -1:
    print(f"2. LoadPalette (OTIR) encontrado em {hex(idx_pal)}.")

# 3. Corrige a tabela _Data do DefaultInitialiseVDP (0xA4 -> 0xA0 e Reg 7 -> 0x00)
tabela_vdp_orig = bytearray([
    0x04, 0x80, 0xA4, 0x81, 0xFF, 0x82, 0xFF, 0x85,
    0xFF, 0x86, 0xFF, 0x87, 0x00, 0x88, 0x00, 0x89, 0xFF, 0x8A
])
idx_tabela = rom.find(tabela_vdp_orig)
if idx_tabela != -1:
    rom[idx_tabela + 2] = 0xA0
    rom[idx_tabela + 10] = 0x00
    print(f"3. Tabela DefaultInitialiseVDP corrigida em {hex(idx_tabela)}.")

# 4. Corrige SAM_Screen_Off (0xA4 -> 0xA0) e SAM_Screen_On (0xE4 -> 0xE0)
idx_off = rom.find(bytearray([0x3E, 0xA4, 0xD3, 0xBF, 0x3E, 0x81, 0xD3, 0xBF, 0xC9]))
if idx_off != -1:
    rom[idx_off + 1] = 0xA0
    print(f"4a. SAM_Screen_Off corrigido em {hex(idx_off)}.")

idx_on = rom.find(bytearray([0x3E, 0xE4, 0xD3, 0xBF, 0x3E, 0x81, 0xD3, 0xBF, 0xC9]))
if idx_on != -1:
    rom[idx_on + 1] = 0xE0
    print(f"4b. SAM_Screen_On corrigido em {hex(idx_on)}.")

# 5. Encontra espaço vazio seguro (0x00 ou 0xFF) nos primeiros 32KB para colocar:
#    - Inicialização dos bancos ($FFFC..$FFFF) + BootDelayLoop ($4000) do seu fix do GTA 6
#    - Versão segura (sem OTIR) de LoadPalette e DefaultInitialiseVDP
hook_addr = None
for addr in range(0x0100, 0x7FC0):
    if all(b == 0x00 for b in rom[addr-8:addr+88]) or all(b == 0xFF for b in rom[addr-8:addr+88]):
        hook_addr = addr
        break

if hook_addr is None:
    raise RuntimeError("Espaço livre de 88 bytes não encontrado!")

print(f"5. Espaço livre de 88 bytes encontrado em {hex(hook_addr)}.")

# Monta as rotinas seguras no espaço livre:
# A) Nova LoadPalette sem OTIR (20 bytes)
addr_new_pal = hook_addr
new_load_palette = bytearray([
    0xF5, 0xC5, 0xE5,       # PUSH AF, BC, HL
    0x79, 0xD3, 0xBF,       # LD A, C; OUT (0xBF), A
    0x3E, 0xC0, 0xD3, 0xBF, # LD A, 0xC0; OUT (0xBF), A
    0x7E,                   # loop: LD A, (HL)
    0xD3, 0xBE,             # OUT (0xBE), A
    0x23,                   # INC HL
    0x10, 0xFA,             # DJNZ loop (-6)
    0xE1, 0xC1, 0xF1, 0xC9  # POP HL, BC, AF; RET
])
rom[addr_new_pal : addr_new_pal + len(new_load_palette)] = new_load_palette

# Redireciona o LoadPalette original para o novo sem OTIR
if idx_pal != -1:
    rom[idx_pal : idx_pal + 3] = bytearray([0xC3, addr_new_pal & 0xFF, (addr_new_pal >> 8) & 0xFF])

# B) Nova DefaultInitialiseVDP sem OTIR (18 bytes)
addr_new_vdp = addr_new_pal + len(new_load_palette)
if idx_tabela != -1:
    new_init_vdp = bytearray([
        0xF5, 0xE5, 0xC5,                                   # PUSH AF, HL, BC
        0x21, idx_tabela & 0xFF, (idx_tabela >> 8) & 0xFF,  # LD HL, _Data
        0x06, 0x12,                                         # LD B, 18
        0x0E, 0xBF,                                         # LD C, 0xBF
        0x7E,                                               # loop: LD A, (HL)
        0xED, 0x79,                                         # OUT (C), A
        0x23,                                               # INC HL
        0x10, 0xFA,                                         # DJNZ loop (-6)
        0xC1, 0xE1, 0xF1, 0xC9                              # POP BC, HL, AF; RET
    ])
    rom[addr_new_vdp : addr_new_vdp + len(new_init_vdp)] = new_init_vdp

    # Procura DefaultInitialiseVDP original (E5 C5 21 LL HH 06 12 0E BF ED B3 C1 E1 C9) e redireciona
    init_vdp_orig = bytearray([
        0xE5, 0xC5, 0x21, idx_tabela & 0xFF, (idx_tabela >> 8) & 0xFF,
        0x06, 0x12, 0x0E, 0xBF, 0xED, 0xB3, 0xC1, 0xE1, 0xC9
    ])
    idx_vdp_func = rom.find(init_vdp_orig)
    if idx_vdp_func != -1:
        rom[idx_vdp_func : idx_vdp_func + 3] = bytearray([0xC3, addr_new_vdp & 0xFF, (addr_new_vdp >> 8) & 0xFF])
        print(f"5b. DefaultInitialiseVDP (OTIR) em {hex(idx_vdp_func)} redirecionado para loop seguro!")

# C) Rotina de Boot com Sega Mapper + BootDelayLoop ($4000) do seu fix do GTA 6
addr_boot_fix = addr_new_vdp + 24
bytes_boot = rom[0x0000:0x0006]
if bytes_boot[0:4] == bytearray([0xF3, 0xED, 0x56, 0xC3]):
    destino_original = bytes_boot[4] | (bytes_boot[5] << 8)
    rotina_boot = bytearray([
        0x3E, 0x00,             # LD A, 0x00
        0x32, 0xFC, 0xFF,       # LD (0xFFFC), A
        0x32, 0xFD, 0xFF,       # LD (0xFFFD), A
        0x3C,                   # INC A
        0x32, 0xFE, 0xFF,       # LD (0xFFFE), A
        0x3C,                   # INC A
        0x32, 0xFF, 0xFF,       # LD (0xFFFF), A
        # BootDelayLoop ($4000) do seu fix do GTA 6:
        0x01, 0x00, 0x40,       # LD BC, 0x4000
        0x0B,                   # loop: DEC BC
        0x78,                   # LD A, B
        0xB1,                   # OR C
        0x20, 0xFB,             # JR NZ, loop (-5)
        0xED, 0x56,             # IM 1
        0xC3, destino_original & 0xFF, (destino_original >> 8) & 0xFF
    ])
    rom[addr_boot_fix : addr_boot_fix + len(rotina_boot)] = rotina_boot
    rom[0x0000:0x0006] = bytearray([0xF3, 0xC3, addr_boot_fix & 0xFF, (addr_boot_fix >> 8) & 0xFF, 0x00, 0x00])
    print(f"5c. BootDelayLoop + Sega Mapper injetados em {hex(addr_boot_fix)} -> {hex(destino_original)}.")

# 6. Atualiza Checksum TMR SEGA
csum = calcular_checksum_sms(rom, 0x8000)
struct.pack_into("<H", rom, 0x7FFA, csum)
print(f"6. Checksum atualizado em 0x7FFA: {hex(csum)}")

with open(OUTPUT_ROM, "wb") as f:
    f.write(rom)
