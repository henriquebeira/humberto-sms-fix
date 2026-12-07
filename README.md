# Correção de Compatibilidade: O Desaparecimento de Humberto Dois Trevos (Master System)

Este repositório contém um patcher automatizado em Python (executado via GitHub Actions) para corrigir problemas de vídeo e inicialização em jogos desenvolvidos na engine **S.A.M. (Simple Adventure Maker)**, tornando a ROM 100% compatível com emuladores rigorosos (**BlastEm**) e com o **hardware original** (Master System e Mega Drive via flashcart/EverDrive).

---

## Causas dos Problemas Corrigidos

Emuladores mais permissivos (como Kega Fusion) ignoram limites de velocidade do chip de vídeo e preenchem a memória automaticamente. Já o **BlastEm** e os **consoles reais** exigem sincronia exata de hardware:

1. **Velocidade excessiva da instrução `OTIR` nas portas de vídeo (`$BE` e `$BF`):**
   * As rotinas originais de `DefaultInitialiseVDP` e `LoadPalette` enviavam bytes a cada 21 ciclos de clock. O VDP do Master System 1 precisa de pelo menos 26 a 29 ciclos entre escritas consecutivas; sem essa pausa, a paleta de cores era descartada, resultando em **tela preta com som**.
   * **Solução:** Substituição das instruções `OTIR` por loops manuais (`LD A, (HL); OUT; INC HL; DJNZ`).

2. **Bit inválido no Registrador 1 do VDP (`0xA4` e `0xE4`):**
   * A engine ativava o bit 2 (`0x04`), inexistente no VDP 315-5124 do Master System 1, impedindo a renderização dos tiles.
   * **Solução:** Ajuste para `0xA0` e `0xE0` (modo padrão de 192 linhas).

3. **Cabeçalho `TMR SEGA` com tamanho incorreto (`0x7FFF`):**
   * O arquivo possui 64 KB (`65.536 bytes`), mas o byte `0x7FFF` declarava `0x4C` (32 KB), fazendo o BlastEm ignorar a segunda metade da ROM.
   * **Solução:** Atualização do byte `0x7FFF` para `0x4E` (64 KB) e recálculo automático do *checksum* de 16 bits em `0x7FFA`.

4. **Conflito de interrupção (`VBlank`) em `UpdateSprites`:**
   * A interrupção de quadro disparava no meio da definição de endereço da VRAM (`$7F00`), fazendo com que a coordenada Y do cursor (`0x87`) sobrescrevesse o Tile `0x00` (espaço em branco) e gerasse artefatos na caixa de texto.
   * **Solução:** Sincronização da rotina com `HALT` + `DI` antes da escrita na VRAM e `EI` ao finalizar.

5. **Resíduos de RAM e estabilização do VDP no Mega Drive / EverDrive (*Cold Boot*):**
   * No primeiro *Load* em um flashcart no Mega Drive, o menu do cartucho deixa dados residuais na RAM (`$C000`–`$DFFF`) e chaveia o barramento para modo Master System sem aguardar o VDP estabilizar, gerando sprites fantasmas e tiles corrompidos na primeira tela.
   * **Solução:** Injeção de rotina no boot para zerar os 8 KB de RAM (`LDIR`) seguida de um atraso de estabilização (`BootDelayLoop` de `$4000` ciclos).

---

## Como Usar

### Opção 1: Baixar pelo GitHub Actions (Automático)
1. Acesse a aba **Actions** no topo deste repositório.
2. Clique na execução mais recente com o ícone verde (**Corrigir ROM Master System**).
3. Role até a seção **Artifacts** no final da página e baixe o arquivo **`rom-corrigida-blastem`**.

### Opção 2: Executar localmente com Python
Certifique-se de ter o **Python 3.8+** instalado, coloque o arquivo `jogo.sms` na mesma pasta do script e execute:

```bash
python fix_rom.py
```

O arquivo corrigido será gerado como `jogo_blastem_fix.sms`.
