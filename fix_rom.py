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

# 1. Expande para 128KB (131072 bytes) para ter espaço 100% livre no final e ajusta Header TMR SEGA
# 0x4F = Região Export (0x4) + 128KB (0xF)
rom.extend(b'\xFF' * (131072 - len(rom)))
rom[0x7FFF] = 0x4F

# Espaço livre confirmado em 0x3FA6 (90 bytes livres no Banco 0 fixo)
base_livre = 0x3FA6

# 2. LoadPalette sem OTIR (20 bytes)
padrao_load_palette = bytearray([
    0xF5, 0xC5, 0xE5, 0x79, 0xD3, 0xBF, 0x3E, 0xC0, 0xD3, 0xBF,
    0x0E, 0xBE, 0xED, 0xB3, 0xE1, 0xC1, 0xF1, 0xC9
])
idx_pal = rom.find(padrao_load_palette)
assert idx_pal != -1, "LoadPalette não encontrado!"

addr_pal_segura = base_livre
rotina_pal_segura = bytearray([
    0xF5, 0xC5, 0xE5, 0x79, 0xD3, 0xBF, 0x3E, 0xC0, 0xD3, 0xBF,
    0x7E, 0xD3, 0xBE, 0x23, 0x10, 0xFA, 0xE1, 0xC1, 0xF1, 0xC9
])
rom[addr_pal_segura : addr_pal_segura + len(rotina_pal_segura)] = rotina_pal_segura
rom[idx_pal : idx_pal + 3] = bytearray([0xC3, addr_pal_segura & 0xFF, (addr_pal_segura >> 8) & 0xFF])

# 3. DefaultInitialiseVDP sem OTIR + modo 192 linhas (20 bytes)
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
    0xF5, 0xE5, 0xC5, 0x21, ptr_tabela_lo, ptr_tabela_hi,
    0x06, 0x12, 0x0E, 0xBF, 0x7E, 0xED, 0x79, 0x23, 0x10, 0xFA,
    0xC1, 0xE1, 0xF1, 0xC9
])
rom[addr_vdp_segura : addr_vdp_segura + len(rotina_vdp_segura)] = rotina_vdp_segura
rom[idx_vdp : idx_vdp + 3] = bytearray([0xC3, addr_vdp_segura & 0xFF, (addr_vdp_segura >> 8) & 0xFF])

# 4. UpdateSprites protegido com HALT + DI/EI (47 bytes)
padrao_update_sprites = bytearray([0xAF, 0xD3, 0xBF, 0x3E, 0x7F, 0xD3, 0xBF, 0x21])
idx_upd = rom.find(padrao_update_sprites)
assert idx_upd != -1, "UpdateSprites não encontrado!"

y_lo, y_hi = rom[idx_upd + 8], rom[idx_upd + 9]
xc_lo, xc_hi = rom[idx_upd + 24], rom[idx_upd + 25]

addr_upd_segura = addr_vdp_segura + len(rotina_vdp_segura)
rotina_upd_segura = bytearray([
    0x76, 0xF3,
    0xAF, 0xD3, 0xBF, 0x00, 0x00, 0x3E, 0x7F, 0xD3, 0xBF,
    0x21, y_lo, y_hi, 0x06, 0x40, 0x0E, 0xBE,
    0x00, 0x00, 0xED, 0xA3, 0x20, 0xFA,
    0x3E, 0x80, 0xD3, 0xBF, 0x00, 0x00, 0x3E, 0x7F, 0xD3, 0xBF,
    0x21, xc_lo, xc_hi, 0x06, 0x80,
    0x00, 0x00, 0xED, 0xA3, 0x20, 0xFA,
    0xFB, 0xC9
])
rom[addr_upd_segura : addr_upd_segura + len(rotina_upd_segura)] = rotina_upd_segura
rom[idx_upd : idx_upd + 3] = bytearray([0xC3, addr_upd_segura & 0xFF, (addr_upd_segura >> 8) & 0xFF])

# 5. Rotina de Boot Limpo no Banco 4 (offset físico 0x10000, mapeado em 0x8000):
#    - Zera toda a RAM ($C000 a $DFFF) para apagar lixo do menu do EverDrive (elimina o 'A' na tela!)
#    - Executa BootDelayLoop ($4000) para estabilizar o VDP do Mega Drive
#    - Restaura mapeador padrão e pula para 0x0401 (main)
offset_banco4 = 0x10000
rotina_boot_real_hw = bytearray([
    # Zera RAM $C000..$DFFF (8192 bytes)
    0x21, 0x00, 0xC0,       # LD HL, 0xC000
    0x11, 0x01, 0xC0,       # LD DE, 0xC001
    0x01, 0xFF, 0x1F,       # LD BC, 0x1FFF
    0x36, 0x00,             # LD (HL), 0x00
    0xED, 0xB0,             # LDIR (preenche toda a RAM com 0x00)

    # BootDelayLoop ($4000) para estabilizar VDP do Mega Drive após chaveamento do flashcart
    0x01, 0x00, 0x40,       # LD BC, 0x4000
    0x0B,                   # loop: DEC BC
    0x78,                   # LD A, B
    0xB1,                   # OR C
    0x20, 0xFB,             # JR NZ, loop

    # Restaura mapeador padrão (Banks 0, 1, 2)
    0x3E, 0x00,             # LD A, 0x00
    0x32, 0xFC, 0xFF,       # LD (0xFFFC), A
    0x32, 0xFD, 0xFF,       # LD (0xFFFD), A
    0x3C,                   # INC A (1)
    0x32, 0xFE, 0xFF,       # LD (0xFFFE), A
    0x3C,                   # INC A (2)
    0x32, 0xFF, 0xFF,       # LD (0xFFFF), A

    0xED, 0x56,             # IM 1
    0xC3, 0x01, 0x04        # JP 0x0401 (main original)
])
rom[offset_banco4 : offset_banco4 + len(rotina_boot_real_hw)] = rotina_boot_real_hw

# No boot 0x0000 (6 bytes originais: F3 ED 56 C3 01 04), mapeamos o Banco 4 em 0x8000 e pulamos!
# 6 bytes exatos? Precisamos de 9 bytes (F3 3E 04 32 FF FF C3 00 80), então usamos 0x0008 (RST 08, não usado pelo SAM!)
assert all(b in (0x00, 0xFF) for b in rom[0x0008:0x0018]), "0x0008 não está vazio!"
rom[0x0000:0x0006] = bytearray([0xF3, 0xC3, 0x08, 0x00, 0x00, 0x00]) # DI; JP 0x0008; NOP; NOP
rom[0x0008:0x0010] = bytearray([
    0x3E, 0x04,             # LD A, 4 (Banco 4)
    0x32, 0xFF, 0xFF,       # LD (0xFFFF), A
    0xC3, 0x00, 0x80        # JP 0x8000
])

# 6. SAM_Screen_On / Off (modo 192 linhas)
for i in range(0x0000, 0x4000):
    if rom[i] == 0x3E and rom[i+2] == 0xD3 and rom[i+3] == 0xBF and rom[i+4] == 0x3E and rom[i+5] == 0x81:
        if rom[i+1] == 0xA4:
            rom[i+1] = 0xA0
        elif rom[i+1] == 0xE4:
            rom[i+1] = 0xE0

# 7. Checksum TMR SEGA em 0x7FFA
csum = calcular_checksum_sms(rom, 0x8000)
struct.pack_into("<H", rom, 0x7FFA, csum)
print("Patch para Mega Drive / EverDrive (Cold Boot) aplicado com sucesso!")

with open(OUTPUT_ROM, "wb") as f:
    f.write(rom)
