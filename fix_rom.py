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
print(f"Tamanho original: {tamanho_original} bytes ({hex(tamanho_original)})")
print(f"Header 0x7FF0..0x7FFF: {rom[0x7FF0:0x8000].hex(' ')}")
print(f"Boot 0x0000..0x0010: {rom[0x0000:0x0010].hex(' ')}")
print(f"INT 0x0038..0x0045: {rom[0x0038:0x0045].hex(' ')}")

# 1. Expande para a próxima potência de 2 (ex: 128KB = 131072 bytes)
tamanho_alvo = 32768
while tamanho_alvo < tamanho_original:
    tamanho_alvo *= 2

if tamanho_original < tamanho_alvo:
    rom.extend(b'\xFF' * (tamanho_alvo - tamanho_original))
    print(f"Expandido para: {tamanho_alvo} bytes")

# 2. Procura um bloco vazio real de 32 bytes dentro dos primeiros 32KB (0x0100 a 0x7FEF)
# Apenas trechos preenchidos com 0xFF ou 0x00 contínuos são considerados livres
hook_addr = None
for addr in range(0x0100, 0x7FC0):
    bloco = rom[addr:addr+32]
    if all(b == 0xFF for b in bloco) or all(b == 0x00 for b in bloco):
        # Confirma margem de segurança de 8 bytes antes e depois
        margem = rom[addr-8:addr+40]
        if all(b == bloco[0] for b in margem):
            hook_addr = addr
            break

if hook_addr is None:
    raise RuntimeError("Nenhum bloco vazio de 32 bytes encontrado nos primeiros 32KB!")

print(f"Espaço livre confirmado encontrado em: {hex(hook_addr)}")

# 3. Lê o salto do boot original: F3 ED 56 C3 LL HH
bytes_boot = rom[0x0000:0x0006]
if bytes_boot[0:4] != bytearray([0xF3, 0xED, 0x56, 0xC3]):
    raise ValueError(f"Boot inesperado: {bytes_boot.hex(' ')}")

destino_original = bytes_boot[4] | (bytes_boot[5] << 8)

# 4. Monta a rotina mínima de inicialização do Sega Mapper + VDP Mode 4
# Isso replica exatamente o estado inicial que o Kega Fusion entrega ao jogo
rotina_init = bytearray([
    # Configura Sega Mapper (Pages 0, 1, 2 nos Slots 0, 1, 2)
    0x3E, 0x00,             # LD A, 0x00
    0x32, 0xFC, 0xFF,       # LD (0xFFFC), A
    0x32, 0xFD, 0xFF,       # LD (0xFFFD), A
    0x3C,                   # INC A (1)
    0x32, 0xFE, 0xFF,       # LD (0xFFFE), A
    0x3C,                   # INC A (2)
    0x32, 0xFF, 0xFF,       # LD (0xFFFF), A

    # Garante VDP Reg 0 = 0x04 (Mode 4) e Reg 1 = 0x60 (Display ON + VBlank IRQ)
    0x3E, 0x04,             # LD A, 0x04
    0xD3, 0xBF,             # OUT (0xBF), A
    0x3E, 0x80,             # LD A, 0x80
    0xD3, 0xBF,             # OUT (0xBF), A

    0x3E, 0x60,             # LD A, 0x60
    0xD3, 0xBF,             # OUT (0xBF), A
    0x3E, 0x81,             # LD A, 0x81
    0xD3, 0xBF,             # OUT (0xBF), A

    # Restaura IM 1 e salta para o ponto de entrada original do jogo
    0xED, 0x56,             # IM 1
    0xC3, destino_original & 0xFF, (destino_original >> 8) & 0xFF
])

# Grava a rotina no bloco livre encontrado
rom[hook_addr : hook_addr + len(rotina_init)] = rotina_init

# Atualiza os 6 bytes de 0x0000 para: F3 (DI), C3 LL HH (JP hook_addr), 00 (NOP)
rom[0x0000:0x0006] = bytearray([
    0xF3,
    0xC3, hook_addr & 0xFF, (hook_addr >> 8) & 0xFF,
    0x00, 0x00
])

# 5. Atualiza tamanho e Checksum no header TMR SEGA
codigos_tamanho = {32768: 0x0C, 65536: 0x0E, 131072: 0x0F, 262144: 0x00}
rom[0x7FFF] = (rom[0x7FFF] & 0xF0) | codigos_tamanho.get(tamanho_alvo, 0x0F)
csum = calcular_checksum_sms(rom, 0x8000)
struct.pack_into("<H", rom, 0x7FFA, csum)

with open(OUTPUT_ROM, "wb") as f:
    f.write(rom)

print(f"Patch aplicado com sucesso em {hex(hook_addr)} -> {hex(destino_original)}!")
