.include "src/config/config.inc"

;defines

.def NumOfHashptr 9




.struct vars
  _tmp ds 16
  currPC	dw	;current exec address in script
  buffFlags db	;flags.
  buffBank db		;bank. unused, just for convenience
  buffA	dw
  buffX	dw
  buffY	dw
  buffStack dw	;used to check for stack trashes
.endst

;zp-vars
.enum 0
  iterator INSTANCEOF iteratorStruct
  script INSTANCEOF scriptStruct
  this INSTANCEOF vars
  hashPtr INSTANCEOF oopObjHash NumOfHashptr
  zpLen ds 0
.ende

.def objBrightness hashPtr+12
.def irq.buffer.x this._tmp
.def irq.buffer.y this._tmp+2


;object class static flags, default properties and zero page
.define CLASS.FLAGS OBJECT.FLAGS.Present
.define CLASS.PROPERTIES OBJECT.PROPERTIES.isScript
.define CLASS.ZP_LENGTH zpLen


.base BSL
.bank 0 slot 0


.ramsection "Mad Dog McCree game state" bank 0 slot 1
cpBegin ds 0
cpState dw
cpPage dw
cpCase dw
cpCleared dw
cpSlot dw
cpIndex dw
cpEnd dw
cpRow dw
cpScore dw
cpAmmo dw
cpLives dw
cpContinues dw
cpDifficulty dw
cpPaused dw
cpFeedback dw
cpFlash dw
cpActive dw
cpHit dw
cpButtons dw
cpClock dw
cpFirst dw
cpLast dw
cpLeft dw
cpRight dw
cpTop dw
cpBottom dw
cpMargin dw
cpTraining dw
cpMovie dw
mdNext dw
mdRetry dw
mdZones dw
mdLimit dw
mdHold dw
mdDelay dw
mdAuto dw
mdBonus dw
mdIdle dw
mdDest dw
mdFlags dw
mdShot dw
mdGuide dw
mdPick dw
mdFocus dw
mdAttract dw
cpEndVars ds 0
.ends

.section "scripts"
.accu 16
.index 16

.include "src/main.script"
.include "src/none.script"


.ends
