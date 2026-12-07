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

tamanho_original = len(rom)
tamanho_alvo = 65536
while tamanho_alvo < tamanho_original + 1024:
    tamanho_alvo *= 2

rom.extend(b'\xFF' * (tamanho_alvo - tamanho_original))

# Lê os 6 bytes originais em 0x0000: F3 ED 56 C3 LL HH
bytes_boot = rom[0x0000:0x0006]
if bytes_boot[0:4] != bytearray([0xF3, 0xED, 0x56, 0xC3]):
    raise ValueError(f"Boot inesperado: {bytes_boot.hex(' ')}")

destino_original = bytes_boot[4] | (bytes_boot[5] << 8)

# Usa a última página de 16KB (100% vazia)
ultima_pagina = (tamanho_alvo // 16384) - 1
offset_fisico_hook = ultima_pagina * 16384
endereco_logico_hook = 0x8000

# Coloca um salto pequeno em 0x0066 (logo após NMI em 0x0066? Não! Usa 0x003B após INT 0x0038!)
# Em 0x0038 fica o INT handler (normalmente C3 XX XX = 3 bytes, deixando 0x003B a 0x0065 livre!)
# Vamos verificar se 0x003B..0x0045 está vazio (0x00 ou 0xFF)
stage1_addr = 0x003B
if not all(b in (0x00, 0xFF) for b in rom[stage1_addr:stage1_addr+10]):
    # Alternativa: 0x0070 (após NMI em 0x0066)
    stage1_addr = 0x0070

# Stage 1 (fica no banco 0 fixo, mapeia a última página em 0x8000 e pula para lá)
stage1 = bytearray([
    0x3E, ultima_pagina,    # LD A, ultima_pagina
    0x32, 0xFF, 0xFF,       # LD (0xFFFF), A
    0xC3, 0x00, 0x80        # JP 0x8000
])
rom[stage1_addr : stage1_addr + len(stage1)] = stage1

# Substitui os 6 bytes de 0x0000 por: F3 (DI), C3 LL HH (JP stage1), 00 (NOP) -> Exatos 6 bytes!
rom[0x0000:0x0006] = bytearray([
    0xF3,
    0xC3, stage1_addr & 0xFF, (stage1_addr >> 8) & 0xFF,
    0x00, 0x00
])

# Stage 2 (na última página em 0x8000): Inicializa o VDP por completo e volta ao jogo
rotina_vdp = bytearray([
    0x21, 0x16, 0x80,       # LD HL, 0x8016 (tabela VDP)
    0x06, 0x16,             # LD B, 22
    0x0E, 0xBF,             # LD C, 0xBF
    0xED, 0xB3,             # OTIR
    0x3E, 0x02,             # LD A, 0x02 (restaura página 2 no Slot 2)
    0x32, 0xFF, 0xFF,       # LD (0xFFFF), A
    0xED, 0x56,             # IM 1 (restaura modo de interrupção original!)
    0xC3, destino_original & 0xFF, (destino_original >> 8) & 0xFF, # JP jogo original
    0x00, 0x00, 0x00        # Padding para alinhar em 0x8016
])

tabela_vdp = bytearray([
    0x04, 0x80, # Reg 0: Mode 4
    0x60, 0x81, # Reg 1: Screen ON + Frame Interrupt ON
    0xFF, 0x82, # Reg 2: Name Table 0x3800
    0xFF, 0x83, # Reg 3: Color Table
    0xFF, 0x84, # Reg 4: Pattern Table
    0xFF, 0x85, # Reg 5: Sprite Attribute Table 0x3F00
    0xFF, 0x86, # Reg 6: Sprite Pattern Table
    0x00, 0x87, # Reg 7: Backdrop color
    0x00, 0x88, # Reg 8: Scroll X
    0x00, 0x89, # Reg 9: Scroll Y
    0xFF, 0x8A  # Reg 10: Line counter
])

rom[offset_fisico_hook : offset_fisico_hook + len(rotina_vdp) + len(tabela_vdp)] = rotina_vdp + tabela_vdp

# Atualiza header TMR SEGA
codigos_tamanho = {65536: 0x0E, 131072: 0x0F, 262144: 0x00}
rom[0x7FFF] = (rom[0x7FFF] & 0xF0) | codigos_tamanho.get(tamanho_alvo, 0x0F)
csum = calcular_checksum_sms(rom, 0x8000)
struct.pack_into("<H", rom, 0x7FFA, csum)

with open(OUTPUT_ROM, "wb") as f:
    f.write(rom)

print(f"Sucesso! Stage 1 em {hex(stage1_addr)}, Stage 2 na página {ultima_pagina}, destino {hex(destino_original)}.")
