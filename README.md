O problema de tela preta com som no BlastEm era causado por três incompatibilidades de hardware da engine S.A.M. com a emulação fiel do Master System 1 — somadas a um erro no cabeçalho da ROM.
Enquanto emuladores mais antigos (como o Kega Fusion) ignoram limites de velocidade e corrigem cabeçalhos automaticamente, o BlastEm simula o comportamento elétrico exato do console original, fazendo com que pequenos desvios no código Z80 resultem em falha total de vídeo.

As 4 causas exatas do problema

1. Velocidade excessiva da instrução OTIR nas portas de vídeo ($BE e $BF)
2. Bit inválido no Registrador 1 do VDP (0xA4 e 0xE4)
3. Cabeçalho TMR SEGA declarando tamanho errado (0x7FFF)
4. Conflito de interrupção (VBlank) durante a atualização de sprites (UpdateSprites)

Bônus: compatibilidade com console real (Hardware Original)

Fonte: https://share.google/aimode/K5PQSAm7SGTtMCFN6
