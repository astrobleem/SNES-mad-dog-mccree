; Mad Dog McCree uses all eight BG palettes for the movie. The pointer and
; HUD live entirely in OBJ RAM instead. Initialize once after NEW Msu1.
.include "build/cp-ui/layout.inc"

cp.ui.init:
  php
  rep #$31
  stz.w cp.ui.scoreCache
  ldx.w #CPUI.SIZE-2
-   lda.l cp.ui.oam,x
    sta.w GLOBAL.oamBuffer,x
    dex
    dex
    bpl -

  sep #$20
  ; core.oam.clearAll fills the upload flag with the same byte as the
  ; entries. Don't let core.oam.play wipe our persistent layout on tick 1.
  stz.w GLOBAL.oamUploadFlag
  stz.w GLOBAL.oamClearFlag
  lda #1
  sta.w cp.ui.hudVisible
  lda #OBJSEL_BASE_C000 | OBJSEL_SPRITES_8X8_16X16
  sta.w ObjSel
  lda.w MainScreen
  ora #T_OBJ_ENABLE
  sta.w MainScreen

  ; Both MSU pattern tables end before $c000. Upload the tile atlas and
  ; four color variants using the same forced-blank DMA queue as the video.
  tsx
  lda #DMA_TRANSFER.VRAM
  pha
  pea cp.ui.tiles
  lda #:cp.ui.tiles
  pha
  pea $c000
  pea cp.ui.tiles.end-cp.ui.tiles
  jsr core.dma.registerTransfer
  txs

  lda #DMA_TRANSFER.CGRAM
  pha
  pea cp.ui.colors
  lda #:cp.ui.colors
  pha
  pea $0100
  pea cp.ui.colors.end-cp.ui.colors
  jsr core.dma.registerTransfer
  txs

  ; Initialize all 128 Y positions and both size/X bits per OBJ. Subsequent
  ; frames change the low table only, leaving unused objects off screen.
  lda #DMA_TRANSFER.OAM
  pha
  pea cp.ui.oam
  lda #:cp.ui.oam
  pha
  pea 0
  pea cp.ui.oam.end-cp.ui.oam
  jsr core.dma.registerTransfer
  txs
  plp
  rts

cp.ui.draw:
  php
  rep #$31
  sep #$20
  jsr cp.ui.status
  jsr cp.ui.pointer
  jsr cp.ui.markers
  jsr cp.ui.guide

  lda.w cpState
  beq cp.ui.compact
  cmp #8
  beq cp.ui.compact
  cmp #11
  beq cp.ui.compact
  lda.w cp.ui.hudVisible
  bne cp.ui.counters
  inc.w cp.ui.hudVisible
  ; Restore the positions of the counters when leaving the title / help.
  ldx #CPUI.SCORE+1
-   lda.l cp.ui.oam,x
    sta.w GLOBAL.oamBuffer,x
    inx
    inx
    inx
    inx
    cpx #CPUI.SIZE
    bcc -
cp.ui.counters:
  jsr cp.ui.values
  bra cp.ui.upload

cp.ui.compact:
  lda.w cp.ui.hudVisible
  beq cp.ui.upload
  stz.w cp.ui.hudVisible
  lda #239
  ldx #CPUI.SCORE+1
-   sta.w GLOBAL.oamBuffer,x
    inx
    inx
    inx
    inx
    cpx #CPUI.SIZE
    bcc -

cp.ui.upload:
  tsx
  lda #DMA_TRANSFER.OAM
  pha
  pea GLOBAL.oamBuffer
  lda #RAM
  pha
  pea 0
  pea CPUI.SIZE
  jsr core.dma.registerTransfer
  txs
  plp
  rts

; Display the current device, or temporarily replace its name with feedback.
; Reticle priorities are calibration, last action, active window, neutral.
cp.ui.status:
  .ACCU 8
  ldx.w pointerDevice
  lda.w scopeCalibrating
  beq +
    ldx #10
    bra cp.ui.gotStatus
+ lda.w cpFlash
  beq +
    lda.w cpFeedback
    beq +
    clc
    adc #3
    rep #$20
    and #$ff
    tax
    sep #$20
    bra cp.ui.gotStatus
+ lda.w cpState
  cmp #3
  bne cp.ui.gotStatus
  lda.w cpAmmo
  bne cp.ui.gotStatus
  ldx #6
cp.ui.gotStatus:
  lda.l cp.ui.flags,x
  cpx #4
  bcs +
    ldy.w cpActive
    beq +
      lda #$34
+ sta.w cp.ui.reticleFlags
  lda.l cp.ui.labels,x
  ldx #0
-   sta.w GLOBAL.oamBuffer&$ffff+CPUI.STATUS+2,x
    inc a
    inx
    inx
    inx
    inx
    cpx #24
    bcc -
  rts
cp.ui.labels:
  .db CPUI.PAD, CPUI.MOUSE, CPUI.SCOPE, CPUI.JUSTIFIER
  .db CPUI.HIT, CPUI.RELOAD, CPUI.EMPTY, CPUI.MISS, CPUI.CLEAR, CPUI.HIT, CPUI.AIM
cp.ui.flags:
  .db $30, $30, $30, $30
  .db $32, $30, $36, $36, $32, $32, $34

; The center pip is at (7,7) in the 16x16 sprite. Pick the negative-X
; alias at the left edge instead of clamping the sprite away from the aim.
cp.ui.pointer:
  lda #239
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.CURSOR+1
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.EDGE+1
  lda.w cpState
  cmp #11
  beq cp.ui.noPointer
  lda.w scopeCalibrating
  beq +
    lda #128-7
    sta.w GLOBAL.oamBuffer&$ffff+CPUI.CURSOR
    lda.w pointerTop
    clc
    adc #80-7
    sta.w GLOBAL.oamBuffer&$ffff+CPUI.CURSOR+1
    lda #4
    sta.w GLOBAL.oamBuffer&$ffff+CPUI.CURSOR+2
    rts
+ lda.w cpPaused
  bne cp.ui.noPointer
  ldx #CPUI.CURSOR
  lda.w pointerPixelX
  sec
  sbc #7
  bcs +
    ldx #CPUI.EDGE
+ sta.w GLOBAL.oamBuffer,x
  lda.w pointerPixelY
  clc
  adc.w pointerTop
  sec
  sbc #7
  sta.w GLOBAL.oamBuffer&$ffff+1,x
  stz.w GLOBAL.oamBuffer&$ffff+2,x
  lda.w cp.ui.reticleFlags
  sta.w GLOBAL.oamBuffer&$ffff+3,x
cp.ui.noPointer:
  rts

; Movie Assist only. Preview the same bounds tested by cp.play for 8
; picture frames. Only the game updates cpActive and accepts a hit.
cp.ui.guide:
  lda.w cpMovie
  beq cp.ui.hideGuide
  lda.w cpDifficulty
  cmp #1
  bne cp.ui.hideGuide
  lda.w cpState
  cmp #3
  bne cp.ui.hideGuide
  lda.w cpHit
  ora.w cpPaused
  ora.w scopeCalibrating
  bne cp.ui.hideGuide
  ldx.w GLOBAL.currentFrame
  beq cp.ui.hideGuide
  rep #$20
  lda.w cpLast
  cmp.w cpClock
  bcc cp.ui.hideGuide
  lda.w cpFirst
  sec
  sbc.w cpClock
  bcc cp.ui.showGuide
  cmp #9
  bcc cp.ui.showGuide
cp.ui.hideGuide:
  sep #$20
  lda #239
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+1
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+5
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+9
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+13
  rts
cp.ui.showGuide:
  sep #$20
  lda.w cpLeft
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+8
  lda.w cpRight
  sec
  sbc #7
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+4
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+12
  lda.w cpTop
  clc
  adc.w pointerTop
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+1
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+5
  lda.w cpBottom
  clc
  adc.w pointerTop
  sec
  sbc #7
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+9
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+13

  ; Flip one tile horizontally and vertically. Match the reticle's gold
  ; active-window palette, independent of any temporary reload feedback.
  lda.w cpActive
  beq +
    lda #4
+ ora #$30
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+3
  eor #$40
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+7
  eor #$c0
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+11
  eor #$40
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.GUIDE+15
  rts

cp.ui.markers:
  ; Completion checks are part of the town card.
cp.ui.pause:
  lda #239
  ldx.w cpPaused
  beq +
    ldx.w scopeCalibrating
    bne +
    lda.w pointerTop
    clc
    adc #76
+ ldx #0
-   sta.w GLOBAL.oamBuffer&$ffff+CPUI.PAUSE+1,x
    inx
    inx
    inx
    inx
    cpx #32
    bcc -
  rts

cp.ui.values:
  lda.w cpContinues
  clc
  adc #CPUI.DIGIT0
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.CREDITS+2
  ldy.w cpLives
  ldx #0
-   lda #CPUI.HEART_OFF
    cpy #0
    beq +
      inc a
      dey
+   sta.w GLOBAL.oamBuffer&$ffff+CPUI.LIVES+2,x
    inx
    inx
    inx
    inx
    cpx #12
    bcc -

  ldy.w cpAmmo
  ldx #0
-   lda #CPUI.CHARGE_OFF
    cpy #0
    beq +
      inc a
      dey
+   sta.w GLOBAL.oamBuffer&$ffff+CPUI.AMMO+2,x
    inx
    inx
    inx
    inx
    cpx #24
    bcc -

  ; Recompute the five score digits only when the score changes. Avoid the
  ; hardware divider, which the input path can use during the interrupt.
  rep #$31
  lda.w cpScore
  cmp.w cp.ui.scoreCache
  beq cp.ui.sameScore
  sta.w cp.ui.scoreCache
  ldx #0
cp.ui.digit:
  ldy #CPUI.DIGIT0
-   cmp.l cp.ui.places,x
    bcc +
    sbc.l cp.ui.places,x
    iny
    bra -
+ pha
  tya
  sep #$20
  sta.w GLOBAL.oamBuffer&$ffff+CPUI.SCORE+2,x
  rep #$31
  pla
  inx
  inx
  inx
  inx
  cpx #20
  bcc cp.ui.digit
cp.ui.sameScore:
  sep #$20
  rts
cp.ui.places:
  .dw 10000, 0, 1000, 0, 100, 0, 10, 0, 1, 0

.ACCU 16
.INDEX 16
