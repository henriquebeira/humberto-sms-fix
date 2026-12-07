import struct

INPUT_ROM = "jogo.sms"
OUTPUT_ROM = "jogo_blastem_fix.sms"

with open(INPUT_ROM, "rb") as f:
    rom = bytearray(f.read())

# Imprime o código exato do main (0x0401) e do VBLHandler (0x0038) da ROM original!
print(f"MAIN (0x0401..0x0481): {rom[0x0401:0x0481].hex(' ')}")
print(f"VBL  (0x0038..0x0066): {rom[0x0038:0x0066].hex(' ')}")

# Também procura todas as sequências com D3 BF (OUT (0xBF), A) e ED B3 (OTIR) nos primeiros 16KB
print("\n--- Ocorrências de OTIR (ED B3) nos primeiros 16KB ---")
for i in range(0x0000, 0x4000):
    if rom[i] == 0xED and rom[i+1] == 0xB3:
        print(f"OTIR em {hex(i)}: contexto = {rom[i-12:i+6].hex(' ')}")

print("\n--- Ocorrências de escrita no Reg 1 do VDP (3E XX D3 BF 3E 81 D3 BF) ---")
for i in range(0x0000, 0x4000):
    if rom[i] == 0x3E and rom[i+2] == 0xD3 and rom[i+3] == 0xBF and rom[i+4] == 0x3E and rom[i+5] == 0x81:
        print(f"VDP Reg 1 em {hex(i)}: valor = {hex(rom[i+1])} | contexto = {rom[i-4:i+10].hex(' ')}")

with open(OUTPUT_ROM, "wb") as f:
    f.write(rom)
