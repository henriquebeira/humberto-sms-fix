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

# 1. Corrige o byte de tamanho do Header TMR SEGA em 0x7FFF
# Estava 0x4C (Export + 32KB). Mudamos para 0x4E (Export + 64KB)
rom[0x7FFF] = 0x4E
print(f"Byte 0x7FFF atualizado para: {hex(rom[0x7FFF])}")

# 2. Procura todas as escritas no Registrador 1 do VDP (LD A, val -> 3E XX; OUT (0xBF), A -> D3 BF; LD A, 0x81 -> 3E 81; OUT (0xBF), A -> D3 BF)
# Se o jogo escrever no Reg 1 com o bit 6 (0x40 = Screen ON) desligado, ativamos o bit 6!
alteracoes_vdp = 0
for i in range(len(rom) - 8):
    # Padrão: 3E <val> D3 BF 3E 81 D3 BF
    if (rom[i] == 0x3E and rom[i+2] == 0xD3 and rom[i+3] == 0xBF and
        rom[i+4] == 0x3E and rom[i+5] == 0x81 and rom[i+6] == 0xD3 and rom[i+7] == 0xBF):
        val_reg1 = rom[i+1]
        print(f"Encontrado escrita VDP Reg 1 em {hex(i)}: valor = {hex(val_reg1)}")
        # Garante bit 6 (0x40 = Display Enable) ativo
        if (val_reg1 & 0x40) == 0:
            rom[i+1] = val_reg1 | 0x40
            alteracoes_vdp += 1
            print(f"  -> Corrigido para {hex(rom[i+1])} (Display ON)")

    # Verifica também escrita no Reg 0 (0x80) para garantir Mode 4 (bit 2 = 0x04)
    if (rom[i] == 0x3E and rom[i+2] == 0xD3 and rom[i+3] == 0xBF and
        rom[i+4] == 0x3E and rom[i+5] == 0x80 and rom[i+6] == 0xD3 and rom[i+7] == 0xBF):
        val_reg0 = rom[i+1]
        print(f"Encontrado escrita VDP Reg 0 em {hex(i)}: valor = {hex(val_reg0)}")

# 3. Também verifica se o jogo usa porta de controle VDP via registro C (ex: LD C, 0xBF -> 0E BF)
# Procura sequência: 3E <val> ED 79 (OUT (C), A) 3E 81 ED 79
for i in range(len(rom) - 8):
    if (rom[i] == 0x3E and rom[i+2] == 0xED and rom[i+3] == 0x79 and
        rom[i+4] == 0x3E and rom[i+5] == 0x81 and rom[i+6] == 0xED and rom[i+7] == 0x79):
        val_reg1 = rom[i+1]
        print(f"Encontrado escrita VDP Reg 1 (via C) em {hex(i)}: valor = {hex(val_reg1)}")
        if (val_reg1 & 0x40) == 0:
            rom[i+1] = val_reg1 | 0x40
            alteracoes_vdp += 1
            print(f"  -> Corrigido para {hex(rom[i+1])} (Display ON)")

print(f"Total de correções diretas no VDP Reg 1: {alteracoes_vdp}")

# 4. Recalcula e grava o Checksum oficial de 16 bits em 0x7FFA
csum = calcular_checksum_sms(rom, 0x8000)
struct.pack_into("<H", rom, 0x7FFA, csum)
print(f"Checksum atualizado em 0x7FFA: {hex(csum)}")

with open(OUTPUT_ROM, "wb") as f:
    f.write(rom)
