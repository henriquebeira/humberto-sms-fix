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

# 1. Corrige Header TMR SEGA (0x7FFF: 0x4C -> 0x4E para 64KB)
rom[0x7FFF] = 0x4E
print("1. Header 0x7FFF ajustado para 0x4E (64KB).")

# 2. Corrige tabela _Data do DefaultInitialiseVDP em 0x1156 (0xA4 -> 0xA0 e Reg 7 -> 0x00)
tabela_addr = 0x1156
print(f"Tabela VDP original em 0x1156: {rom[tabela_addr:tabela_addr+18].hex(' ')}")
if rom[tabela_addr+2] == 0xA4 and rom[tabela_addr+3] == 0x81:
    rom[tabela_addr+2] = 0xA0   # Reg 1 = %10100000 (192 linhas padrão SMS1)
if rom[tabela_addr+11] == 0x87:
    rom[tabela_addr+10] = 0x00  # Reg 7 = borda preta (0x00)
print(f"2. Tabela VDP corrigida em 0x1156: {rom[tabela_addr:tabela_addr+18].hex(' ')}")

# 3. Corrige SAM_Screen_On em 0x0A2D (0xE4 -> 0xE0) e qualquer outro 0xA4/0xE4 no Reg 1
if rom[0x0A2D:0x0A35] == bytearray([0x3E, 0xE4, 0xD3, 0xBF, 0x3E, 0x81, 0xD3, 0xBF]):
    rom[0x0A2E] = 0xE0
    print("3a. SAM_Screen_On em 0x0A2D corrigido (0xE4 -> 0xE0).")

for i in range(0x0000, 0x4000):
    if rom[i] == 0x3E and rom[i+2] == 0xD3 and rom[i+3] == 0xBF and rom[i+4] == 0x3E and rom[i+5] == 0x81:
        if rom[i+1] == 0xA4:
            rom[i+1] = 0xA0
            print(f"3b. SAM_Screen_Off em {hex(i)} corrigido (0xA4 -> 0xA0).")
        elif rom[i+1] == 0xE4:
            rom[i+1] = 0xE0
            print(f"3c. SAM_Screen_On em {hex(i)} corrigido (0xE4 -> 0xE0).")

# 4. Usa o espaço livre confirmado em 0x3FA6 (86 bytes livres antes de 0x4000)
# para hospedar as rotinas seguras SEM OTIR (iguais ao seu fix do GTA 6):
# - New_DefaultInitialiseVDP (20 bytes)
# - New_LoadPalette (20 bytes)
# - Boot_Mapper_And_Delay (25 bytes)
base_livre = 0x3FA6

# A) New_DefaultInitialiseVDP (substitui OTIR de 0x115A por loop lento com OUT (C), A)
addr_vdp = base_livre
rotina_vdp = bytearray([
    0xF5, 0xE5, 0xC5,       # PUSH AF, HL, BC
    0x21, 0x56, 0x11,       # LD HL, 0x1156
    0x06, 0x12,             # LD B, 18
    0x0E, 0xBF,             # LD C, 0xBF
    0x7E,                   # loop: LD A, (HL)
    0xED, 0x79,             # OUT (C), A
    0x23,                   # INC HL
    0x10, 0xFA,             # DJNZ loop
    0xC1, 0xE1, 0xF1, 0xC9  # POP BC, HL, AF; RET
])
rom[addr_vdp : addr_vdp + len(rotina_vdp)] = rotina_vdp
# Redireciona 0x115A (E5 C5 21 56 11...) -> JP addr_vdp
rom[0x115A : 0x115D] = bytearray([0xC3, addr_vdp & 0xFF, (addr_vdp >> 8) & 0xFF])
print(f"4a. DefaultInitialiseVDP (0x115A) redirecionado para loop seguro em {hex(addr_vdp)}.")

# B) New_LoadPalette (substitui OTIR de 0x11CF por loop lento com OUT (0xBE), A)
addr_pal = addr_vdp + len(rotina_vdp)
rotina_pal = bytearray([
    0xF5, 0xC5, 0xE5,       # PUSH AF, BC, HL
    0x79, 0xD3, 0xBF,       # LD A, C; OUT (0xBF), A
    0x3E, 0xC0, 0xD3, 0xBF, # LD A, 0xC0; OUT (0xBF), A
    0x7E,                   # loop: LD A, (HL)
    0xD3, 0xBE,             # OUT (0xBE), A
    0x23,                   # INC HL
    0x10, 0xFA,             # DJNZ loop
    0xE1, 0xC1, 0xF1, 0xC9  # POP HL, BC, AF; RET
])
rom[addr_pal : addr_pal + len(rotina_pal)] = rotina_pal
# Redireciona 0x11CF (F5 C5 E5 79 D3 BF...) -> JP addr_pal
rom[0x11CF : 0x11D2] = bytearray([0xC3, addr_pal & 0xFF, (addr_pal >> 8) & 0xFF])
print(f"4b. LoadPalette (0x11CF) redirecionado para loop seguro em {hex(addr_pal)}.")

# C) Boot_Mapper_And_Delay (inicializa $FFFC..$FFFF + BootDelayLoop $4000 antes de pular para 0x0401)
addr_boot = addr_pal + len(rotina_pal)
rotina_boot = bytearray([
    0x3E, 0x00,             # LD A, 0x00
    0x32, 0xFC, 0xFF,       # LD (0xFFFC), A
    0x32, 0xFD, 0xFF,       # LD (0xFFFD), A
    0x3C,                   # INC A
    0x32, 0xFE, 0xFF,       # LD (0xFFFE), A
    0x3C,                   # INC A
    0x32, 0xFF, 0xFF,       # LD (0xFFFF), A
    0x01, 0x00, 0x40,       # LD BC, 0x4000 (BootDelayLoop do seu fix)
    0x0B,                   # loop: DEC BC
    0x78,                   # LD A, B
    0xB1,                   # OR C
    0x20, 0xFB,             # JR NZ, loop
    0xED, 0x56,             # IM 1
    0xC3, 0x01, 0x04        # JP 0x0401 (main original)
])
rom[addr_boot : addr_boot + len(rotina_boot)] = rotina_boot
rom[0x0000 : 0x0006] = bytearray([0xF3, 0xC3, addr_boot & 0xFF, (addr_boot >> 8) & 0xFF, 0x00, 0x00])
print(f"4c. BootDelayLoop + Sega Mapper gravados em {hex(addr_boot)} (termina em {hex(addr_boot + len(rotina_boot))}).")

# 5. Recalcula Checksum TMR SEGA em 0x7FFA
csum = calcular_checksum_sms(rom, 0x8000)
struct.pack_into("<H", rom, 0x7FFA, csum)
print(f"5. Checksum atualizado em 0x7FFA: {hex(csum)}")

with open(OUTPUT_ROM, "wb") as f:
    f.write(rom)
