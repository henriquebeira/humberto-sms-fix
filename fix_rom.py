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

# 1. Header TMR SEGA: 0x4C -> 0x4E (64KB)
rom[0x7FFF] = 0x4E

# Espaço livre confirmado em 0x3FA6 (90 bytes livres de 0x3FA6 a 0x3FFF)
base_livre = 0x3FA6

# 2. Corrige LoadPalette (substitui OTIR por loop seguro com OUT (0xBE), A)
padrao_load_palette = bytearray([
    0xF5, 0xC5, 0xE5, 0x79, 0xD3, 0xBF, 0x3E, 0xC0, 0xD3, 0xBF,
    0x0E, 0xBE, 0xED, 0xB3, 0xE1, 0xC1, 0xF1, 0xC9
])
idx_pal = rom.find(padrao_load_palette)
assert idx_pal != -1, "LoadPalette não encontrado!"

addr_pal_segura = base_livre
rotina_pal_segura = bytearray([
    0xF5, 0xC5, 0xE5,       # PUSH AF, BC, HL
    0x79, 0xD3, 0xBF,       # LD A, C; OUT (0xBF), A
    0x3E, 0xC0, 0xD3, 0xBF, # LD A, 0xC0; OUT (0xBF), A
    0x7E,                   # loop: LD A, (HL)
    0xD3, 0xBE,             # OUT (0xBE), A
    0x23,                   # INC HL
    0x10, 0xFA,             # DJNZ loop
    0xE1, 0xC1, 0xF1, 0xC9  # POP HL, BC, AF; RET
])
rom[addr_pal_segura : addr_pal_segura + len(rotina_pal_segura)] = rotina_pal_segura
rom[idx_pal : idx_pal + 3] = bytearray([0xC3, addr_pal_segura & 0xFF, (addr_pal_segura >> 8) & 0xFF])

# 3. Corrige DefaultInitialiseVDP (substitui OTIR por loop seguro + modo 192 linhas)
idx_vdp = -1
for i in range(0x1000, 0x1300):
    if (rom[i] == 0xE5 and rom[i+1] == 0xC5 and rom[i+2] == 0x21 and
        rom[i+5] == 0x06 and rom[i+6] == 0x12 and rom[i+7] == 0x0E and
        rom[i+8] == 0xBF and rom[i+9] == 0xED and rom[i+10] == 0xB3 and
        rom[i+11] == 0xC1 and rom[i+12] == 0xE1 and rom[i+13] == 0xC9):
        idx_vdp = i
        break

assert idx_vdp != -1, "DefaultInitialiseVDP não encontrado!"
ptr_tabela_lo = rom[idx_vdp + 3]
ptr_tabela_hi = rom[idx_vdp + 4]
addr_tabela = ptr_tabela_lo | (ptr_tabela_hi << 8)

if rom[addr_tabela + 2] == 0xA4:
    rom[addr_tabela + 2] = 0xA0
if rom[addr_tabela + 11] == 0x87:
    rom[addr_tabela + 10] = 0x00

addr_vdp_segura = addr_pal_segura + len(rotina_pal_segura)
rotina_vdp_segura = bytearray([
    0xF5, 0xE5, 0xC5,                   # PUSH AF, HL, BC
    0x21, ptr_tabela_lo, ptr_tabela_hi, # LD HL, addr_tabela
    0x06, 0x12,                         # LD B, 18
    0x0E, 0xBF,                         # LD C, 0xBF
    0x7E,                               # loop: LD A, (HL)
    0xED, 0x79,                         # OUT (C), A
    0x23,                               # INC HL
    0x10, 0xFA,                         # DJNZ loop
    0xC1, 0xE1, 0xF1, 0xC9              # POP BC, HL, AF; RET
])
rom[addr_vdp_segura : addr_vdp_segura + len(rotina_vdp_segura)] = rotina_vdp_segura
rom[idx_vdp : idx_vdp + 3] = bytearray([0xC3, addr_vdp_segura & 0xFF, (addr_vdp_segura >> 8) & 0xFF])

# 4. Corrige UpdateSprites (substitui os dois OTIR por OUTI + JR NZ = 28 ciclos, evitando sujar o Tile 0 da fonte!)
# Cria helper de 5 bytes: ED A3 (OUTI) + 20 FC (JR NZ, -4) + C9 (RET)
addr_outi_loop = addr_vdp_segura + len(rotina_vdp_segura)
rom[addr_outi_loop : addr_outi_loop + 5] = bytearray([0xED, 0xA3, 0x20, 0xFC, 0xC9])

# Procura e substitui os OTIR de UpdateSprites (01 40 BE ED B3 e 01 80 BE ED B3)
for padrao_spr in [bytearray([0x01, 0x40, 0xBE, 0xED, 0xB3]), bytearray([0x01, 0x80, 0xBE, 0xED, 0xB3])]:
    idx_spr = rom.find(padrao_spr)
    if idx_spr != -1:
        # Mantém LD BC, 0xXXBE (3 bytes) e troca ED B3 (2 bytes) -> não cabe CALL (3 bytes) no lugar de 2 bytes,
        # então trocamos LD BC, 0xXXBE; OTIR (5 bytes) por:
        # 06 XX (LD B, count -> 2 bytes) + CD LL HH (CALL addr_outi_loop -> 3 bytes) = Exatos 5 bytes!
        count_val = padrao_spr[1]
        rom[idx_spr : idx_spr + 5] = bytearray([
            0x06, count_val,
            0xCD, addr_outi_loop & 0xFF, (addr_outi_loop >> 8) & 0xFF
        ])
        print(f"UpdateSprites OTIR corrigido em {hex(idx_spr)} (count={hex(count_val)}).")

# 5. Corrige SAM_Screen_On (0xE4 -> 0xE0) e SAM_Screen_Off (0xA4 -> 0xA0)
for i in range(0x0000, 0x4000):
    if rom[i] == 0x3E and rom[i+2] == 0xD3 and rom[i+3] == 0xBF and rom[i+4] == 0x3E and rom[i+5] == 0x81:
        if rom[i+1] == 0xA4:
            rom[i+1] = 0xA0
        elif rom[i+1] == 0xE4:
            rom[i+1] = 0xE0

# 6. Atualiza Checksum TMR SEGA em 0x7FFA
csum = calcular_checksum_sms(rom, 0x8000)
struct.pack_into("<H", rom, 0x7FFA, csum)
print(f"Finalizado com sucesso! Bytes usados no espaço livre: {(addr_outi_loop + 5) - base_livre}/90. Checksum: {hex(csum)}")

with open(OUTPUT_ROM, "wb") as f:
    f.write(rom)
