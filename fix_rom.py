import struct

INPUT_ROM = "jogo.sms"
OUTPUT_ROM = "jogo_blastem_fix.sms"

def calcular_checksum_sms(data, tamanho_calculo):
    checksum = 0
    for i in range(tamanho_calculo):
        # Pula os 16 bytes do header TMR SEGA (0x7FF0 a 0x7FFF)
        if 0x7FF0 <= i <= 0x7FFF:
            continue
        checksum = (checksum + data[i]) & 0xFFFF
    return checksum

with open(INPUT_ROM, "rb") as f:
    rom = bytearray(f.read())

# 1. Ajusta o tamanho da ROM para potência de 2 (ex: 64KB = 65536 ou 128KB = 131072)
# O BlastEm exige tamanhos padrão para mapear os bancos de memória corretamente.
tamanho_atual = len(rom)
tamanho_alvo = 32768
while tamanho_alvo < tamanho_atual:
    tamanho_alvo *= 2

if tamanho_atual < tamanho_alvo:
    rom.extend(b'\xFF' * (tamanho_alvo - tamanho_atual))
    print(f"ROM expandida de {tamanho_atual} para {tamanho_alvo} bytes.")

# 2. Define o byte de tamanho no header TMR SEGA (offset 0x7FFF)
# 0x0C = 32KB, 0x0E = 64KB, 0x0F = 128KB, 0x00 = 256KB
codigos_tamanho = {
    32768: 0x0C,
    65536: 0x0E,
    131072: 0x0F,
    262144: 0x00,
    524288: 0x01
}
rom[0x7FFF] = (rom[0x7FFF] & 0xF0) | codigos_tamanho.get(tamanho_alvo, 0x0F)

# 3. Recalcula e grava o Checksum de 16 bits (Little Endian) em 0x7FFA - 0x7FFB
# Para ROMs >= 64KB, o cálculo padrão considera os primeiros 32KB (0x8000) ou total conforme código
csum = calcular_checksum_sms(rom, min(tamanho_alvo, 0x8000))
struct.pack_into("<H", rom, 0x7FFA, csum)
print(f"Novo Checksum gravado em 0x7FFA: {hex(csum)}")

with open(OUTPUT_ROM, "wb") as f:
    f.write(rom)
