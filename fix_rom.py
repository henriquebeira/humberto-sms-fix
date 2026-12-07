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

# 2. Corrige a tabela _Data do DefaultInitialiseVDP (tira o bit 0x04 inválido do Reg 1: 0xA4 -> 0xA0)
tabela_vdp_orig = bytearray([0x04, 0x80, 0xA4, 0x81, 0xFF, 0x82, 0xFF, 0x85, 0xFF, 0x86, 0xFF, 0x87, 0x00, 0x88, 0x00, 0x89, 0xFF, 0x8A])
idx_tabela = rom.find(tabela_vdp_orig)
if idx_tabela != -1:
    rom[idx_tabela + 2] = 0xA0  # Reg 1 = %10100000 (192 linhas padrão SMS1)
    rom[idx_tabela + 10] = 0x00 # Reg 7 = borda preta (0x00)
    print(f"2. Tabela DefaultInitialiseVDP corrigida em {hex(idx_tabela)}.")
else:
    print("Aviso: Tabela DefaultInitialiseVDP não encontrada pelo padrão exato.")

# 3. Corrige SAM_Screen_Off (0xA4 -> 0xA0) e SAM_Screen_On (0xE4 -> 0xE0)
screen_off_orig = bytearray([0x3E, 0xA4, 0xD3, 0xBF, 0x3E, 0x81, 0xD3, 0xBF, 0xC9])
idx_off = rom.find(screen_off_orig)
if idx_off != -1:
    rom[idx_off + 1] = 0xA0
    print(f"3a. SAM_Screen_Off corrigido em {hex(idx_off)} (0xA4 -> 0xA0).")

screen_on_orig = bytearray([0x3E, 0xE4, 0xD3, 0xBF, 0x3E, 0x81, 0xD3, 0xBF, 0xC9])
idx_on = rom.find(screen_on_orig)
if idx_on != -1:
    rom[idx_on + 1] = 0xE0
    print(f"3b. SAM_Screen_On corrigido em {hex(idx_on)} (0xE4 -> 0xE0).")

# 4. Inicializa os bancos do Sega Mapper (0xFFFC..0xFFFF) no boot usando o espaço livre em 0x3FA6
# Vimos no log anterior que 0x0000 é: F3 ED 56 C3 01 04 (DI; IM 1; JP 0x0401)
# E que 0x3FA6 tem zeros livres!
hook_addr = 0x3FA6
if rom[0x0000:0x0006] == bytearray([0xF3, 0xED, 0x56, 0xC3, 0x01, 0x04]) and all(b == 0x00 for b in rom[hook_addr:hook_addr+24]):
    rotina_mapper = bytearray([
        0x3E, 0x00,             # LD A, 0x00
        0x32, 0xFC, 0xFF,       # LD (0xFFFC), A (RAM control = 0)
        0x32, 0xFD, 0xFF,       # LD (0xFFFD), A (Slot 0 = Bank 0)
        0x3C,                   # INC A (1)
        0x32, 0xFE, 0xFF,       # LD (0xFFFE), A (Slot 1 = Bank 1)
        0x3C,                   # INC A (2)
        0x32, 0xFF, 0xFF,       # LD (0xFFFF), A (Slot 2 = Bank 2)
        0xED, 0x56,             # IM 1
        0xC3, 0x01, 0x04        # JP main (0x0401)
    ])
    rom[hook_addr : hook_addr + len(rotina_mapper)] = rotina_mapper
    rom[0x0000:0x0006] = bytearray([0xF3, 0xC3, hook_addr & 0xFF, (hook_addr >> 8) & 0xFF, 0x00, 0x00])
    print("4. Inicialização do Sega Mapper injetada com segurança em 0x3FA6.")

# 5. Recalcula e grava o Checksum oficial de 16 bits em 0x7FFA
csum = calcular_checksum_sms(rom, 0x8000)
struct.pack_into("<H", rom, 0x7FFA, csum)
print(f"5. Checksum atualizado em 0x7FFA: {hex(csum)}")

with open(OUTPUT_ROM, "wb") as f:
    f.write(rom)
