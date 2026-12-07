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

# 1. Garante tamanho padrão (potência de 2, mínimo 64KB)
tamanho_atual = len(rom)
tamanho_alvo = 65536
while tamanho_alvo < tamanho_atual:
    tamanho_alvo *= 2

if tamanho_atual < tamanho_alvo:
    rom.extend(b'\xFF' * (tamanho_alvo - tamanho_atual))

# 2. Analisa os primeiros 3 bytes do boot em 0x0000
# Na engine S.A.M. (z88dk/SDCC), 0x0000 geralmente tem: F3 (DI) seguido de C3 XX XX (JP addr) ou 31 XX XX (LD SP, addr)
bytes_originais = rom[0x0000:0x0004]
print(f"Bytes originais em 0x0000: {bytes_originais.hex(' ')}")

# Escolhemos um local seguro no final do primeiro banco de 16KB (ex: 0x3FD0)
# Verificamos se está vazio (0xFF ou 0x00)
hook_addr = 0x3FD0
if not all(b in (0x00, 0xFF) for b in rom[hook_addr:hook_addr+32]):
    # Caso 0x3FD0 esteja ocupado, usa 0x7FC0 (logo antes do header SDSC/TMR SEGA)
    hook_addr = 0x7FC0

# Monta a rotina Z80 de inicialização de vídeo e mapeador
rotina_init = bytearray([
    0xF3,                   # DI (desabilita interrupções durante setup)
    # Configura Sega Mapper padrão (Bancos 0, 1, 2)
    0x3E, 0x00,             # LD A, 0x00
    0x32, 0xFC, 0xFF,       # LD (0xFFFC), A (RAM control)
    0x32, 0xFD, 0xFF,       # LD (0xFFFD), A (Slot 0 = Page 0)
    0x3C,                   # INC A (A = 1)
    0x32, 0xFE, 0xFF,       # LD (0xFFFE), A (Slot 1 = Page 1)
    0x3C,                   # INC A (A = 2)
    0x32, 0xFF, 0xFF,       # LD (0xFFFF), A (Slot 2 = Page 2)
    # Configura Registrador 0 do VDP (Modo 4 ativo)
    0x3E, 0x04,             # LD A, 0x04
    0xD3, 0xBF,             # OUT (0xBF), A
    0x3E, 0x80,             # LD A, 0x80 (Reg 0)
    0xD3, 0xBF,             # OUT (0xBF), A
    # Configura Registrador 1 do VDP (Liga a tela + VBlank IRQ)
    0x3E, 0x60,             # LD A, 0x60 (Bit 6 = Display ON, Bit 5 = Frame IRQ ON)
    0xD3, 0xBF,             # OUT (0xBF), A
    0x3E, 0x81,             # LD A, 0x81 (Reg 1)
    0xD3, 0xBF,             # OUT (0xBF), A
])

# Se 0x0000 começava com F3 C3 LL HH (DI; JP addr), pulamos direto para addr
if bytes_originais[0] == 0xF3 and bytes_originais[1] == 0xC3:
    destino_original = bytes_originais[2] | (bytes_originais[3] << 8)
    rotina_init.extend([0xC3, destino_original & 0xFF, (destino_original >> 8) & 0xFF])
    # Substitui 0x0000 por JP hook_addr + NOP
    rom[0x0000:0x0004] = bytes([0xC3, hook_addr & 0xFF, (hook_addr >> 8) & 0xFF, 0x00])
# Se 0x0000 começava com C3 LL HH (JP addr)
elif bytes_originais[0] == 0xC3:
    destino_original = bytes_originais[1] | (bytes_originais[2] << 8)
    rotina_init.extend([0xC3, destino_original & 0xFF, (destino_original >> 8) & 0xFF])
    rom[0x0000:0x0003] = bytes([0xC3, hook_addr & 0xFF, (hook_addr >> 8) & 0xFF])
else:
    # Caso comece com outra instrução de 3 bytes (ex: LD SP, $DFF0 -> 31 F0 DF)
    rotina_init.extend(bytes_originais[0:3])
    rotina_init.extend([0xC3, 0x03, 0x00]) # Volta para 0x0003
    rom[0x0000:0x0003] = bytes([0xC3, hook_addr & 0xFF, (hook_addr >> 8) & 0xFF])

# Grava a rotina no endereço livre
rom[hook_addr : hook_addr + len(rotina_init)] = rotina_init
print(f"Rotina VDP injetada em {hex(hook_addr)} ({len(rotina_init)} bytes).")

# 3. Atualiza tamanho e Checksum TMR SEGA
codigos_tamanho = {65536: 0x0E, 131072: 0x0F, 262144: 0x00}
rom[0x7FFF] = (rom[0x7FFF] & 0xF0) | codigos_tamanho.get(tamanho_alvo, 0x0F)

csum = calcular_checksum_sms(rom, 0x8000)
struct.pack_into("<H", rom, 0x7FFA, csum)

with open(OUTPUT_ROM, "wb") as f:
    f.write(rom)
