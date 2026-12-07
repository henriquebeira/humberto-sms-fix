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

# 4. Corrige UpdateSprites com WAIT_VRAM (3 NOPs + OUTI + JR NZ = 40 ciclos/byte)
# Helper de 8 bytes: 00 00 00 (3 NOPs) + ED A3 (OUTI) + 20 F9 (JR NZ, -7) + C9 (RET)
addr_wait_vram_loop = addr_vdp_segura + len(rotina_vdp_segura)
rom[addr_wait_vram_loop : addr_wait_vram_loop + 8] = bytearray([
    0x00, 0x00, 0x00,       # WAIT_VRAM (3 NOPs)
    0xED, 0xA3,             # OUTI (usa C = 0xBE, decrementa B)
    0x20, 0xF9,             # JR NZ, -7 (volta para os 3 NOPs enquanto B != 0)
    0xC9                    # RET
])

# Procura e substitui os OTIR de UpdateSprites (01 40 BE ED B3 e 01 80 BE ED B3)
# Nota: mantemos LD BC, 0xXXBE no próprio local (não sobrescrevemos os 3 primeiros bytes!),
# e no lugar de ED B3 (OTIR, 2 bytes) precisamos de 3 bytes para CALL addr_wait_vram_loop.
# Para ganhar 1 byte sem deslocar nada:
# Original (14 bytes): AF D3 BF 3E 7F D3 BF 21 LL HH 01 CC BE ED B3
# Novo     (14 bytes): AF D3 BF 3E 7F D3 BF 21 LL HH 06 CC 0E BE CD LL HH (15 bytes -> usamos 0x76 HALT de 1 byte antes!)
# Ainda mais simples: no helper addr_wait_vram_loop, carregamos LD C, 0xBE (0E BE) dentro dele!
# Assim, substituímos os 5 bytes (01 CC BE ED B3) por: 06 CC (2 bytes) + CD LL HH (3 bytes) = Exatos 5 bytes!
addr_wait_vram_loop = addr_vdp_segura + len(rotina_vdp_segura)
rom[addr_wait_vram_loop : addr_wait_vram_loop + 10] = bytearray([
    0x0E, 0xBE,             # LD C, 0xBE (garante porta de dados VRAM!)
    0x00, 0x00, 0x00,       # WAIT_VRAM (3 NOPs)
    0xED, 0xA3,             # OUTI
    0x20, 0xF9,             # JR NZ, -7
    0xC9                    # RET
])

for padrao_spr in [bytearray([0x01, 0x40, 0xBE, 0xED, 0xB3]), bytearray([0x01, 0x80, 0xBE, 0xED, 0xB3])]:
    idx_spr = rom.find(padrao_spr)
    if idx_spr != -1:
        count_val = padrao_spr[1]
        rom[idx_spr : idx_spr + 5] = bytearray([
            0x06, count_val,
            0xCD, addr_wait_vram_loop & 0xFF, (addr_wait_vram_loop >> 8) & 0xFF
        ])
        print(f"UpdateSprites corrigido com WAIT_VRAM em {hex(idx_spr)} (count={hex(count_val)}).")

# 5. Também garante que ClearVRAM e SAM_ClearTextArea não sujem o Tile 0 no BlastEm
# (No SAM_ClearTextArea, a tela já está desligada por SAM_Screen_Off)
for i in range(0x0000, 0x4000):
    if rom[i] == 0x3E and rom[i+2] == 0xD3 and rom[i+3] == 0xBF and rom[i+4] == 0x3E and rom[i+5] == 0x81:
        if rom[i+1] == 0xA4:
            rom[i+1] = 0xA0
        elif rom[i+1] == 0xE4:
            rom[i+1] = 0xE0

# 6. Atualiza Checksum TMR SEGA em 0x7FFA
csum = calcular_checksum_sms(rom, 0x8000)
struct.pack_into("<H", rom, 0x7FFA, csum)
print(f"Finalizado! Bytes usados: {(addr_wait_vram_loop + 10) - base_livre}/90. Checksum: {hex(csum)}")

with open(OUTPUT_ROM, "wb") as f:
    f.write(rom)
