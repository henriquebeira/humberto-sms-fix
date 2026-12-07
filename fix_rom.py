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

# Imprime a rotina de vídeo chamada em 0x105D para diagnóstico
print(f"Rotina 0x105D..0x1090: {rom[0x105D:0x1090].hex(' ')}")

# 1. Procura bloco vazio de 40 bytes com 0x00 OU 0xFF nos primeiros 32KB (0x0100..0x7FEF)
hook_addr = None
for addr in range(0x0100, 0x7FC0):
    bloco = rom[addr-8:addr+48]
    if all(b == 0x00 for b in bloco) or all(b == 0xFF for b in bloco):
        hook_addr = addr
        break

if hook_addr is None:
    raise RuntimeError("Nenhum bloco vazio (0x00 ou 0xFF) encontrado!")

print(f"Espaço vazio encontrado em: {hex(hook_addr)}")

# 2. Corrige o byte de tamanho do Header TMR SEGA em 0x7FFF para 64KB (0x4E)
rom[0x7FFF] = 0x4E

# 3. Substitui os 8 bytes em 0x0A2D (3E 64 D3 BF 3E 81 D3 BF) por CALL hook_addr + 5 NOPs
alvo_vdp = 0x0A2D
if rom[alvo_vdp:alvo_vdp+8] != bytearray([0x3E, 0x64, 0xD3, 0xBF, 0x3E, 0x81, 0xD3, 0xBF]):
    raise ValueError(f"Bytes inesperados em 0x0A2D: {rom[alvo_vdp:alvo_vdp+8].hex(' ')}")

rom[alvo_vdp:alvo_vdp+8] = bytearray([
    0xCD, hook_addr & 0xFF, (hook_addr >> 8) & 0xFF,
    0x00, 0x00, 0x00, 0x00, 0x00
])

# 4. Injeta a configuração completa do VDP Modo 4 antes de ligar a tela
rotina_modo4 = bytearray([
    # Reg 0 = 0x04 (Modo 4 Master System)
    0x3E, 0x04, 0xD3, 0xBF, 0x3E, 0x80, 0xD3, 0xBF,
    # Reg 2 = 0xFF (Name Table 0x3800)
    0x3E, 0xFF, 0xD3, 0xBF, 0x3E, 0x82, 0xD3, 0xBF,
    # Reg 5 = 0xFF (Sprite Attribute Table 0x3F00)
    0x3E, 0xFF, 0xD3, 0xBF, 0x3E, 0x85, 0xD3, 0xBF,
    # Reg 6 = 0xFF (Sprite Pattern Generator 0x2000)
    0x3E, 0xFF, 0xD3, 0xBF, 0x3E, 0x86, 0xD3, 0xBF,
    # Reg 1 = 0x64 (Instrução original: Display ON + VBlank IRQ + Mode 4)
    0x3E, 0x64, 0xD3, 0xBF, 0x3E, 0x81, 0xD3, 0xBF,
    0xC9 # RET
])

rom[hook_addr : hook_addr + len(rotina_modo4)] = rotina_modo4
print(f"Hook Modo 4 gravado em {hex(hook_addr)} com sucesso!")

# 5. Atualiza Checksum TMR SEGA
csum = calcular_checksum_sms(rom, 0x8000)
struct.pack_into("<H", rom, 0x7FFA, csum)
print(f"Checksum atualizado em 0x7FFA: {hex(csum)}")

with open(OUTPUT_ROM, "wb") as f:
    f.write(rom)
