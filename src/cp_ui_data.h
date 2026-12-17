.include "src/config/config.inc"

.ramsection "Mad Dog McCree OBJ state" bank 0 slot 1
  cp.ui.scoreCache dw
  cp.ui.hudVisible db
  cp.ui.reticleFlags db
.ends

.base BSL
.bank 0 slot 0
