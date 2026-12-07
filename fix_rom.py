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

# Mostra o contexto da rotina de vídeo encontrada em 0x0A2D
print(f"Contexto 0x0A10..0x0A40: {rom[0x0A10:0x0A40].hex(' ')}")

# 1. Corrige o byte de tamanho do Header TMR SEGA em 0x7FFF para 64KB (0x4E)
rom[0x7FFF] = 0x4E

# 2. Procura um espaço 100% vazio (32 bytes de 0xFF) nos primeiros 32KB (0x0100..0x7FEF)
hook_addr = None
for addr in range(0x0100, 0x7FC0):
    if all(b == 0xFF for b in rom[addr-8:addr+40]):
        hook_addr = addr
        break

if hook_addr is None:
    raise RuntimeError("Nenhum bloco vazio encontrado!")

# 3. Em 0x0A2D temos exatamente 8 bytes:
# 3E 64 D3 BF 3E 81 D3 BF (LD A, 0x64; OUT (0xBF), A; LD A, 0x81; OUT (0xBF), A)
# Vamos substituir esses 8 bytes por um CALL hook_addr (3 bytes) + 5 NOPs (0x00)
alvo_vdp = 0x0A2D
if rom[alvo_vdp:alvo_vdp+8] != bytearray([0x3E, 0x64, 0xD3, 0xBF, 0x3E, 0x81, 0xD3, 0xBF]):
    raise ValueError(f"Bytes inesperados em 0x0A2D: {rom[alvo_vdp:alvo_vdp+8].hex(' ')}")

rom[alvo_vdp:alvo_vdp+8] = bytearray([
    0xCD, hook_addr & 0xFF, (hook_addr >> 8) & 0xFF,  # CALL hook_addr (3 bytes)
    0x00, 0x00, 0x00, 0x00, 0x00                      # 5 NOPs (5 bytes)
])

# 4. Na rotina injetada (hook_addr), configuramos TODOS os registradores críticos do Modo 4
# antes de executar o comando original (Reg 1 = 0x64) e retornar (RET)!
rotina_modo4 = bytearray([
    # Reg 0 = 0x04 (ATIVA MODO 4 DO MASTER SYSTEM - Essencial para o BlastEm!)
    0x3E, 0x04,             # LD A, 0x04
    0xD3, 0xBF,             # OUT (0xBF), A
    0x3E, 0x80,             # LD A, 0x80
    0xD3, 0xBF,             # OUT (0xBF), A

    # Reg 2 = 0xFF (Name Table base address 0x3800)
    0x3E, 0xFF,             # LD A, 0xFF
    0xD3, 0xBF,             # OUT (0xBF), A
    0x3E, 0x82,             # LD A, 0x82
    0xD3, 0xBF,             # OUT (0xBF), A

    # Reg 5 = 0xFF (Sprite Attribute Table base address 0x3F00)
    0x3E, 0xFF,             # LD A, 0xFF
    0xD3, 0xBF,             # OUT (0xBF), A
    0x3E, 0x85,             # LD A, 0x85
    0xD3, 0xBF,             # OUT (0xBF), A

    # Reg 6 = 0xFF (Sprite Pattern Generator base address 0x2000)
    0x3E, 0xFF,             # LD A, 0xFF
    0xD3, 0xBF,             # OUT (0xBF), A
    0x3E, 0x86,             # LD A, 0x86
    0xD3, 0xBF,             # OUT (0xBF), A

    # Executa a instrução original que estava em 0x0A2D (Reg 1 = 0x64: Display ON + VBlank IRQ)
    0x3E, 0x64,             # LD A, 0x64
    0xD3, 0xBF,             # OUT (0xBF), A
    0x3E, 0x81,             # LD A, 0x81
    0xD3, 0xBF,             # OUT (0xBF), A

    0xC9                    # RET (volta para 0x0A35)
])

rom[hook_addr : hook_addr + len(rotina_modo4)] = rotina_modo4
print(f"Hook Modo 4 aplicado com sucesso: 0x0A2D -> CALL {hex(hook_addr)}")

# 5. Atualiza o Checksum no header TMR SEGA
csum = calcular_checksum_sms(rom, 0x8000)
struct.pack_into("<H", rom, 0x7FFA, csum)
print(f"Checksum atualizado em 0x7FFA: {hex(csum)}")

with open(OUTPUT_ROM, "wb") as f:
    f.write(rom)
